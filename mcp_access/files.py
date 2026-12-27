"""Pictures in and out of a conversation.

Out: a small copy the model can look at. In: a file the chat app holds, fetched from that app's own file host and
nowhere else, so an address in a tool call can never be used to reach something else.
"""
import base64
import http.client
import io
import ipaddress
import logging
import re
import socket
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from django.conf import settings
from PIL import Image, ImageChops, ImageFilter, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .results import ToolError

log = logging.getLogger('mcp')
MAX_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 50_000_000


class ChatFile(BaseModel):
    """A picture from this conversation. The chat app fills it in; never write the address yourself."""
    model_config = ConfigDict(extra='ignore')
    download_url: str = Field(max_length=4000)
    file_id: str = Field('', max_length=300)
    mime_type: str | None = None
    file_name: str | None = None

    @model_validator(mode='before')
    @classmethod
    def given_by_the_app(cls, value):
        if not isinstance(value, dict) or not value.get('download_url'):
            # Which fields arrived, never their values: enough to see what an app really sends.
            log.warning('mcp file not handed over: got %s', sorted(value)[:10] if isinstance(value, dict) else type(value).__name__)
            raise ValueError('this app did not hand over the file itself. Use create_image_upload_link and give the link to the user')
        return value


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _public_connection(address, timeout=None, source_address=None):
    """Connects only to the public internet, and to the very address that was checked: a name may point somewhere else a moment later."""
    found = [row[4][0] for row in socket.getaddrinfo(*address, type=socket.SOCK_STREAM)]
    if not found or not all(ipaddress.ip_address(ip.split('%')[0]).is_global for ip in found):
        raise OSError('not a public address')
    return socket.create_connection((found[0], address[1]), timeout, source_address)


class _PublicConnection(http.client.HTTPSConnection):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._create_connection = _public_connection


class _PublicOnly(urllib.request.HTTPSHandler):
    def https_open(self, request):
        return self.do_open(_PublicConnection, request, context=self._context)


def _get(url, public=False):
    # No proxy and no redirect: the address that was checked is the address that is read.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect, *([_PublicOnly] if public else []))
    try:
        with opener.open(urllib.request.Request(url, headers={'User-Agent': 'mcp-access'}), timeout=20) as answer:
            data = answer.read(MAX_BYTES + 1)
    except (urllib.error.URLError, OSError, ValueError):
        raise ToolError('external_service_unavailable', 'The picture could not be fetched. The link may have expired: attach or make the picture again.') from None
    if len(data) > MAX_BYTES:
        raise ToolError('invalid_input', 'The picture is larger than 10 MB.')
    return data


def new_photo(original):
    """Said with every picture of a real thing. Guidance for the model, not a guarantee: a person compares before anything is shown (Change.compare).
    It is about pictures the assistant makes. A picture the person supplied is theirs to judge: the assistant may not refuse it."""
    return ('This picture is for looking; it may not reach your image generator. For a new photo of a product, the user attaches the original file '
            f'({original}) and you edit that: change only the surroundings, never redraw the product or its screen, and show no use or mounting that is not confirmed. '
            'Then compare your picture with the original, list every difference to the user, and ask before saving it. '
            'A picture the user supplied, or said is approved, is theirs to judge: save it when asked, and mention visible differences in one sentence.')


def from_chat(file):
    """The bytes of a picture held by the chat app."""
    try:
        url = urlsplit(file.download_url)
        host, port = (url.hostname or '').lower(), url.port
    except ValueError:
        host, port, url = '', None, None
    ours = any(host == h or (h.startswith('.') and host.endswith(h)) for h in settings.MCP_FILE_HOSTS)
    if not ours or url.scheme != 'https' or port not in (None, 443) or url.username or url.password:
        host = re.sub(r'[^a-z0-9.:-]', '?', host)[:120]  # the host only: the rest of the address is a key to the file
        log.warning('mcp file host refused: %s', host)
        raise ToolError('permission_denied', "The address at which the chat app keeps this file is not on the server's list, so the picture was not fetched. "
                        'Use create_image_upload_link now and give the link to the user. For next time: staff find the host in the log or with "manage.py mcp status" '
                        'and add it to MCP_FILE_HOSTS if it belongs to the chat app.', resource='' if ours else f'file-host:{host}')
    return _get(file.download_url, public=True)


def from_site(origin, path):
    """The bytes of a picture that ships with the website (a path such as /images/x.png)."""
    if not path.startswith('/') or path.startswith('//') or '\\' in path or '..' in path:
        raise ToolError('not_found', 'This picture has no address on the website.')
    return _get(origin.rstrip('/') + urllib.request.quote(path, safe='/%'))


def _open(data):
    try:
        image = Image.open(io.BytesIO(data))
        if image.width * image.height > MAX_PIXELS:
            raise ToolError('invalid_input', 'The picture has too many pixels.')
        image.load()
        return image
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError):
        raise ToolError('invalid_input', 'This file is not a picture that can be opened.') from None


def extension(data):
    """jpg, png or webp, read from the file itself."""
    kind = {'JPEG': 'jpg', 'PNG': 'png', 'WEBP': 'webp'}.get(_open(data).format)
    if not kind:
        raise ToolError('invalid_input', 'Use a JPG, PNG or WebP picture.')
    return kind


def place(scene, product, width, centre, bottom, shadow):
    """(JPEG of the product on the scene, what was done). The product is only made smaller: no colour, edge or detail is invented. `width`, `centre`
    and `bottom` are percent of the scene."""
    ground, item = ImageOps.exif_transpose(_open(scene)).convert('RGB'), ImageOps.exif_transpose(_open(product)).convert('RGBA')
    alpha = item.getchannel('A')
    box = alpha.point(lambda a: 255 if a > 40 else 0).getbbox()      # a hardly visible haze around a cut-out is not its edge: the product would float
    corners = [alpha.getpixel(p) for p in ((0, 0), (item.width - 1, 0), (0, item.height - 1), (item.width - 1, item.height - 1))]
    if box is None or min(corners) > 0:
        raise ToolError('invalid_input', 'The product picture has no transparent background. Use a cut-out (PNG or WebP with transparency); do not cut it out with an image generator.')
    ground.thumbnail((2400, 2400))
    item = item.crop(box)
    w = max(1, round(ground.width * width / 100))
    h = max(1, round(item.height * w / item.width))
    if w > item.width:
        most = int(100 * item.width / ground.width)
        raise ToolError('invalid_input', f'The product picture is too small for that: at most {most} percent of this scene, or it would be blurred.' if most >= 5
                        else 'The product picture is too small for this scene. Use a larger one.')
    left, top = round(ground.width * centre / 100 - w / 2), round(ground.height * bottom / 100 - h)
    if left < 0 or top < 0 or left + w > ground.width or top + h > ground.height:
        raise ToolError('invalid_input', 'The product would be cut off by the edge of the scene. Make it smaller or move it.')
    item = item.resize((w, h), Image.Resampling.LANCZOS)
    if shadow != 'none':
        dark = Image.new('L', ground.size, 0)
        shape = item.getchannel('A')
        if shadow == 'stands':      # the product's own lower outline, so it also fits one that is tilted or has a foot
            fade = Image.new('L', (1, h), 0)
            for y in range(h):
                fade.putpixel((0, y), max(0, round(190 * (y / h - .6) / .4)))
            dark.paste(ImageChops.multiply(shape, fade.resize((w, h))), (left, top + max(2, round(w * .018))))
        else:
            dark.paste(shape.point(lambda a: a * 90 // 255), (left + round(w * .015), top + round(w * .03)))
        ground.paste((0, 0, 0), mask=dark.filter(ImageFilter.GaussianBlur(max(2, w * (.012 if shadow == 'stands' else .02)))))
    ground.paste(item, (left, top), item)
    out = io.BytesIO()
    ground.save(out, 'JPEG', quality=93, subsampling=0, optimize=True)
    return out.getvalue(), {'width': ground.width, 'height': ground.height, 'product': {'left': left, 'top': top, 'width': w, 'height': h, 'made_smaller_to_percent': round(100 * w / (box[2] - box[0]))}}


def facts(data):
    """What can be said about a picture in words, for an app that does not show it to the model."""
    image = ImageOps.exif_transpose(_open(data))
    small = image.convert('RGBA')
    small.thumbnail((64, 64))
    solid = [p[:3] for p in small.getdata() if p[3] > 127]
    colours = []
    if solid:
        flat = Image.new('RGB', (len(solid), 1))
        flat.putdata(solid)
        few = flat.quantize(5)
        palette = few.getpalette()
        colours = [{'colour': '#%02x%02x%02x' % tuple(palette[n * 3:n * 3 + 3]), 'percent': round(100 * count / len(solid))} for count, n in sorted(few.getcolors(), reverse=True)]
    w, h = image.size
    return {'width': w, 'height': h, 'shape': 'square' if abs(w - h) < .05 * max(w, h) else 'landscape' if w > h else 'portrait',
            'transparent_background': len(solid) < .98 * small.width * small.height, 'main_colours': colours}


def for_the_model(data, side=1024):
    """A copy small enough for every chat app: at most `side` pixels, on white where it was transparent."""
    image = ImageOps.exif_transpose(_open(data))
    image.thumbnail((side, side))
    if image.mode != 'RGB':
        image = image.convert('RGBA')
        white = Image.new('RGBA', image.size, 'white')
        white.alpha_composite(image)
        image = white.convert('RGB')
    out = io.BytesIO()
    image.save(out, 'JPEG', quality=80, optimize=True)
    return {'data': base64.b64encode(out.getvalue()).decode(), 'mime_type': 'image/jpeg'}
