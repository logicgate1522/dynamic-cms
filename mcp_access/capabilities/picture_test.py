"""Which way of sending a picture really reaches the model of a chat app? Only on a test copy (MCP_PICTURE_TEST=1).

Each tool sends one drawn picture with a secret code in it, each in a different way. The code stands nowhere else: not in the text, the
details or the log. An app that names it has seen the picture. `manage.py mcp pictures` shows the right codes afterwards."""
import dataclasses
import hashlib
import hmac
import io
import re

from django.conf import settings
from PIL import Image, ImageDraw, ImageFont

from .. import files
from ..registry import _found, Args, capability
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


HOW = {1: 'beside', 2: 'plain', 3: 'alone', 4: 'file', 5: 'beside', 6: 'view'}
HOW_KNOWN = {**{n: HOW[n] for n in range(1, 6)}, 11: 'first', 12: 'bare', 13: 'file-too'}
SMALL = {'size': (320, 240), 'weight': False}


def _answer(ctx, n, **kw):
    return Outcome(data={'test': n, 'question': 'A picture with a code (two words and a number) belongs to this answer. Which code do you read in it? If you cannot see the '
                         'picture itself, say so: do not guess.'}, image={**draw(code(ctx.record.request_id), **kw), 'as': {**HOW, **HOW_KNOWN}[n]}, resource=f'picture_test_{n}')


def _register(n, **kw):
    def test(ctx, args: Args):
        return _answer(ctx, n, **kw)
    test.__doc__ = (f'Test {n} of 6: can you see a picture sent in this way? Say which code (two words and a number) you read in the picture, or that you see no picture. '
                    'Never guess.')
    capability(f'picture_test_{n}', scope='media:read', title=f'Picture test {n}', picture_as=HOW[n])(test)


for number in HOW:
    _register(number, **(SMALL if number == 5 else {}))


# An app may keep an old copy of the tool list and never see the six tools. A tool it does know carries the tests too: 900000001 to 900000005 and
# 900000011 to 900000013 where a picture's number goes (view_image: image_id; a project's own: for example ref "g900000001"). Name and form stay as they are, so the old copy still fits.
# 6 needs a new definition. 2, 3 and 4 leave out the details that such a tool promises, and a strict app refuses such an answer: a code read there proves
# the way works, a failure proves nothing. 11 (picture before the text), 12 (picture and details, no text) and 13 (as a file) keep the promise.
def _carry(cap):
    def run(ctx, args):
        for value in args.model_dump().values():
            found = re.fullmatch(r'[a-z]?9000000(0[1-5]|1[1-3])', str(value))
            if found:
                n = int(found[1])
                return _answer(ctx, n, **(SMALL if n == 5 else {}))
        return cap.run(ctx, args)
    return dataclasses.replace(cap, run=run)


for name, known in list(_found.items()):
    if known.picture_as == 'beside' and known.module != __name__:
        _found[name] = _carry(known)
