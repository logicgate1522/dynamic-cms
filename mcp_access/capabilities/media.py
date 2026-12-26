"""Images. The AI never sends a web address to fetch: a person or coding client uploads through a one-time link."""
import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.urls import reverse
from django.utils import timezone
from pydantic import Field

from api.models import UploadedImage
from api.views import ImageUsageView, RetrieveImage

from ..models import McpUpload
from ..registry import SENSITIVE, WRITE, Args, capability
from ..results import Change, Outcome, Preview, ToolError
from .content import changes_between

SHOWN = ('id', 'image_url', 'category', 'alt_text', 'title', 'caption', 'width', 'height', 'file_size', 'format', 'uploaded_at')


class ImageSearch(Args):
    search: str = Field('', max_length=120, description='Part of the alt text, title, category or file name')
    missing_alt_text: bool = False
    page: int = Field(1, ge=1, le=1000)


@capability('list_images', scope='media:read', title='List images')
def list_images(ctx, args: ImageSearch):
    """Uploaded images, newest first, 30 at a time."""
    from django.db.models import Q
    rows = UploadedImage.objects.all()
    if args.missing_alt_text:
        rows = rows.filter(alt_text='')
    if args.search:
        rows = rows.filter(Q(alt_text__icontains=args.search) | Q(title__icontains=args.search) | Q(category__icontains=args.search) | Q(image__icontains=args.search))
    total, start = rows.count(), (args.page - 1) * 30
    ids = list(rows.values_list('pk', flat=True)[start:start + 30])
    items = [ctx.call(RetrieveImage, pk=pk) for pk in ids]
    return {'total': total, 'page': args.page, 'images': [{k: i.get(k) for k in SHOWN} for i in items], 'more': total > start + 30}


class OneImage(Args):
    image_id: int = Field(ge=1)


@capability('get_image', scope='media:read', title='Get an image')
def get_image(ctx, args: OneImage):
    """One image with its details and where the website uses it."""
    image = ctx.call(RetrieveImage, pk=args.image_id)
    return {**{k: image.get(k) for k in SHOWN}, 'usage': ctx.call(ImageUsageView, pk=args.image_id)['usage']}


class UploadLink(Args):
    alt_text: str = Field(min_length=3, max_length=255, description='What the image shows, for people who cannot see it and for search engines')
    category: str = Field('general', max_length=60, pattern=r'^[-\w ]+$')


@capability('create_image_upload_link', scope='media:manage', title='Get an image upload link', risk=WRITE)
def create_image_upload_link(ctx, args: UploadLink):
    """A private link for uploading ONE image within 15 minutes. Give it to the user to open, or, in a coding client, run:
    curl -F image=@file.jpg <link>. Then find the image with list_images."""
    raw = secrets.token_urlsafe(32)
    row = McpUpload.objects.create(token_hash=hashlib.sha256(raw.encode()).hexdigest(), user=ctx.user, alt_text=args.alt_text, category=args.category,
                                   expires_at=timezone.now() + timedelta(minutes=15))
    return Outcome(data={'upload_url': settings.MCP_ISSUER_URL + reverse('mcp-upload', args=[raw]), 'expires_at': row.expires_at, 'uses': 1})


class ImageDetails(OneImage):
    alt_text: str | None = Field(None, min_length=3, max_length=255)
    title: str | None = Field(None, max_length=255)
    caption: str | None = Field(None, max_length=500)


@capability('update_image_details', scope='media:manage', title='Edit image details', risk=WRITE)
def update_image_details(ctx, args: ImageDetails):
    """Change an image's alt text, title or caption. This is LIVE at once wherever the image takes its text from the library."""
    patch = args.model_dump(exclude={'image_id'}, exclude_none=True)
    if not patch:
        raise ToolError('invalid_input', 'Give at least one field to change.')
    before = ctx.call(RetrieveImage, pk=args.image_id)
    after = ctx.call(RetrieveImage, method='PATCH', data=patch, pk=args.image_id)
    changes = changes_between({k: before[k] for k in patch}, {k: after[k] for k in patch})
    return Outcome(data={k: after.get(k) for k in SHOWN}, resource=f'image:{args.image_id}', changes=changes, recovery='Set the earlier values again.')


def _delete_preview(ctx, args):
    image = ctx.call(RetrieveImage, pk=args.image_id)
    usage = ctx.call(ImageUsageView, pk=args.image_id)['usage']
    if usage:
        raise ToolError('conflict', 'This image is used on the website and cannot be deleted.', {'usage': usage})
    return Preview(summary=f'Delete image {args.image_id} ({image["alt_text"] or image["image_url"]}) for good.', changes=[Change(field='image', before=image['image_url'], after=None)],
                   warnings=['The file cannot be brought back.'], state={'image': image['image'], 'usage': usage})


@capability('delete_image', scope='media:manage', title='Delete an unused image', risk=SENSITIVE, preview=_delete_preview)
def delete_image(ctx, args: OneImage):
    """Delete one image that no page uses."""
    ctx.call(RetrieveImage, method='DELETE', pk=args.image_id)  # refuses (409) if it came into use meanwhile; force is never sent
    return Outcome(data={'deleted': args.image_id}, resource=f'image:{args.image_id}')
