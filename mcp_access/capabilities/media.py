"""Images. The AI cannot make the server fetch a web address: a picture comes from the chat app's own file host, or through a
one-time upload link."""
import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from pydantic import Field

from api.models import UploadedImage
from api.views import ImageUsageView, RetrieveImage, UploadedImageViewSet

from .. import files
from ..models import McpUpload
from ..registry import SENSITIVE, WRITE, Args, capability
from ..results import Change, Outcome, Preview, ToolError
from .content import changes_between

SHOWN = ('id', 'image_url', 'category', 'alt_text', 'title', 'caption', 'width', 'height', 'file_size', 'format', 'uploaded_at')


class ImageSearch(Args):
    search: str = Field('', max_length=120, description='Part of the alt text, title, category or file name')
    folder: str = Field('', max_length=60, description='Only this folder (category), from list_image_folders')
    missing_alt_text: bool = False
    page: int = Field(1, ge=1, le=1000)


@capability('list_images', scope='media:read', title='List images')
def list_images(ctx, args: ImageSearch):
    """Uploaded images, newest first, 30 at a time. Every word of `search` must appear; without a hit the answer names the folders."""
    from django.db.models import Count, Q
    rows = UploadedImage.objects.all()
    if args.missing_alt_text:
        rows = rows.filter(alt_text='')
    if args.folder:
        rows = rows.filter(category__iexact=args.folder)
    for word in args.search.split():
        rows = rows.filter(Q(alt_text__icontains=word) | Q(title__icontains=word) | Q(caption__icontains=word) | Q(category__icontains=word) | Q(image__icontains=word))
    total, start = rows.count(), (args.page - 1) * 30
    ids = list(rows.values_list('pk', flat=True)[start:start + 30])
    items = [ctx.call(RetrieveImage, pk=pk) for pk in ids]
    found = {'total': total, 'page': args.page, 'images': [{k: i.get(k) for k in SHOWN} for i in items], 'more': total > start + 30}
    if total or not (args.search or args.folder):
        return found
    folders = [{'folder': r['category'], 'images': r['n']} for r in UploadedImage.objects.values('category').annotate(n=Count('pk')).order_by('category')]
    return {**found, 'folders': folders[:60], 'next': 'Nothing found, which does not mean there is no such picture: the search reads only the words people wrote about it. '
            'Open a likely folder with `folder` and no `search` (list_image_folders lists them all), or look at a picture with view_image.'}


class OneImage(Args):
    image_id: int = Field(ge=1)


@capability('get_image', scope='media:read', title='Get an image')
def get_image(ctx, args: OneImage):
    """One image with its details and where the website uses it."""
    image = ctx.call(RetrieveImage, pk=args.image_id)
    return {**{k: image.get(k) for k in SHOWN}, 'product_place': UploadedImage.objects.get(pk=args.image_id).product_place, 'usage': ctx.call(ImageUsageView, pk=args.image_id)['usage']}


@capability('view_image', scope='media:read', title='Look at an image', picture=True)
def view_image(ctx, args: OneImage):
    """The picture itself, with its size and main colours as text. For its texts and where it is used, call get_image."""
    image = ctx.call(RetrieveImage, pk=args.image_id)
    with UploadedImage.objects.get(pk=args.image_id).image.open('rb') as f:
        data = f.read()
    return Outcome(data={**{k: image.get(k) for k in SHOWN}, 'looks': files.facts(data), 'for_a_new_photo': files.new_photo(image.get('image_url') or 'image_url')}, image=files.for_the_model(data))


class ChatImage(Args):
    image: files.ChatFile
    alt_text: str = Field(min_length=3, max_length=255, description='What the image shows, for people who cannot see it and for search engines')
    category: str = Field('general', max_length=60, pattern=r'^[-\w ]+$')


@capability('save_chat_image', scope='media:manage', title='Save an image from this chat', risk=WRITE, file_input='image')
def save_chat_image(ctx, args: ChatImage):
    """Puts one picture from this conversation into the image library and returns its image_id. It shows nowhere until it is used: saving
    publishes nothing. A picture the user supplied, or said is approved: save it when asked; mention visible differences from the product in one
    sentence, and do not refuse because of them. A product picture you made or edited yourself: compare it with the original file, list every
    difference to the user, and ask before saving. The server does not check whether a picture shows the product correctly; never say that it did.
    If the app cannot hand over the file, use create_image_upload_link."""
    data = files.from_chat(args.image)
    upload = SimpleUploadedFile(f'chat-{secrets.token_hex(6)}.{(kind := files.extension(data))}', data, content_type=f'image/{"jpeg" if kind == "jpg" else kind}')
    saved = ctx.call(UploadedImageViewSet, method='POST', data={'category': args.category, 'alt_text': args.alt_text}, files={'image': upload})
    return Outcome(data={'image_id': saved['id'], 'image_url': saved.get('image_url')}, resource=f'image:{saved["id"]}', recovery='Delete it with delete_image.')


class UploadLink(Args):
    images: int = Field(1, ge=1, le=10, description='How many images the link accepts')
    alt_text: str = Field(min_length=3, max_length=255, description='What the image shows, for people who cannot see it and for search engines')
    category: str = Field('general', max_length=60, pattern=r'^[-\w ]+$')


@capability('create_image_upload_link', scope='media:manage', title='Get an image upload link', risk=WRITE, alone=True)
def create_image_upload_link(ctx, args: UploadLink):
    """A private link for uploading up to 10 images within 30 minutes. Give it to the user to open, or, in a coding client, run:
    curl -F image=@file.jpg <link>, once per image. Then find them with list_images (newest first) and give each its own alt text."""
    raw = secrets.token_urlsafe(32)
    row = McpUpload.objects.create(token_hash=hashlib.sha256(raw.encode()).hexdigest(), user=ctx.user, alt_text=args.alt_text, category=args.category, remaining=args.images,
                                   expires_at=timezone.now() + timedelta(minutes=30))
    return Outcome(data={'upload_url': settings.MCP_ISSUER_URL + reverse('mcp-upload', args=[raw]), 'expires_at': row.expires_at, 'images': args.images})


class ProductPlace(Args):
    width: int = Field(ge=5, le=95, description='Width of the product, in percent of the scene')
    centre: int = Field(ge=0, le=100, description='Middle of the product from the left, in percent')
    bottom: int = Field(ge=5, le=100, description='Lower edge of the product from the top, in percent')


class ImageDetails(OneImage):
    alt_text: str | None = Field(None, min_length=3, max_length=255)
    title: str | None = Field(None, max_length=255)
    caption: str | None = Field(None, max_length=500)
    product_place: ProductPlace | None = Field(None, description='Only for an empty scene: where a product stands well in it. Used when a product is placed without numbers')


@capability('update_image_details', scope='media:manage', title='Edit image details', risk=WRITE)
def update_image_details(ctx, args: ImageDetails):
    """Change an image's alt text, title or caption, or keep the good place for a product in an empty scene. Texts are LIVE at once wherever the image takes them from the library."""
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
