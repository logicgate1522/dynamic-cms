"""Which way of sending a picture really reaches the model of a chat app? Only on a test copy (MCP_PICTURE_TEST=1).

Each tool sends one drawn picture with a secret code in it, each in a different way. The code stands nowhere else: not in the text, the
details or the log. An app that names it has seen the picture. `manage.py mcp pictures` shows the right codes afterwards."""
import hashlib
import hmac
import io

from django.conf import settings
from PIL import Image, ImageDraw, ImageFont

from .. import files
from ..registry import Args, capability
from ..results import Outcome

WORDS = ('APPLE ANCHOR BASKET BRIDGE CACTUS CANDLE CARROT CASTLE CHERRY COFFEE COPPER CORAL DESERT DOLPHIN DRAGON EAGLE FEATHER FOREST GARDEN GUITAR HAMMER HARBOR ISLAND '
         'JACKET KETTLE LADDER LEMON MAPLE MARBLE MEADOW MIRROR ORANGE ORCHID PEPPER PIANO PILLOW POCKET RABBIT RIBBON RIVER ROCKET SADDLE SILVER SPIDER TEMPLE TIGER TULIP '
         'TUNNEL TURTLE VELVET VIOLIN WALNUT WINDOW WINTER ZEBRA').split()


def code(request_id):
    """The code in the picture of one call. Worked out again from the call's own number, so it is stored nowhere."""
    seed = hmac.new(settings.SECRET_KEY.encode(), f'picture-test:{request_id}'.encode(), hashlib.sha256).digest()
    return f'{WORDS[seed[0] % len(WORDS)]} {WORDS[seed[1] % len(WORDS)]} {10 + seed[2] % 90}'


def draw(text, size=(1024, 768), weight=True):
    """As heavy as a product photo (about 200 KB), or small and plain."""
    image = Image.effect_noise(size, 60).convert('RGB') if weight else Image.new('RGB', size, '#dfe7e2')
    pen, (w, h) = ImageDraw.Draw(image), size
    pen.rectangle((w * .04, h * .3, w * .96, h * .7), fill='white', outline='#12352b', width=max(2, w // 200))
    pen.text((w / 2, h / 2), text, fill='#12352b', font=ImageFont.load_default(w // 14), anchor='mm')
    out = io.BytesIO()
    image.save(out, 'PNG')
    return files.for_the_model(out.getvalue())


def _answer(ctx, n, **kw):
    return Outcome(data={'test': n, 'question': 'A picture with a code (two words and a number) belongs to this answer. Which code do you read in it? If you cannot see the '
                         'picture itself, say so: do not guess.'}, image=draw(code(ctx.record.request_id), **kw))


def _register(n, title, how, **kw):
    def test(ctx, args: Args):
        return _answer(ctx, n, **kw)
    test.__doc__ = (f'Test {n} of 6: can you see a picture sent in this way? Say which code (two words and a number) you read in the picture, or that you see no picture. '
                    'Never guess.')
    capability(f'picture_test_{n}', scope='media:read', title=title, picture_as=how)(test)


_register(1, 'Picture test 1', 'beside')
_register(2, 'Picture test 2', 'plain')
_register(3, 'Picture test 3', 'alone')
_register(4, 'Picture test 4', 'file')
_register(5, 'Picture test 5', 'plain', size=(320, 240), weight=False)
_register(6, 'Picture test 6', 'view')
