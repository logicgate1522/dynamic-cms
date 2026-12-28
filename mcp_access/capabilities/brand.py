"""Brand knowledge: what may be said, pictures in folders, and a real product picture put onto an empty scene without redrawing it."""
import secrets
from typing import Literal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db.models import Count
from pydantic import Field

from api import brand
from api.models import BrandFact, UploadedImage
from api.views import RetrieveImage, UploadedImageViewSet

from .. import files
from ..actions import Action, possible
from ..registry import SENSITIVE, WRITE, Args, capability
from ..results import Change, Outcome, Preview, ToolError

S = BrandFact.Status
RULE = ('Use only the approved ones, and only as they are written: no stronger, no newer number. What is not here is not confirmed: leave it out of texts, or ask the user and '
        'propose it. The kind "missing" lists what nobody has confirmed: never fill it in. A proposed or refused one must not appear in any text.')


def _row(f):
    return {'fact_id': f.pk, 'kind': f.kind, 'topic': f.topic, 'text': f.text, 'status': f.status, **({'source': f.source} if f.source else {}), **({'replaces': f.replaces_id} if f.replaces_id else {})}


class Facts(Args):
    include: Literal['approved', 'proposed', 'all'] = 'approved'
    topic: str = Field('', max_length=80)


@capability('get_brand_facts', scope='cms:read', title='What may be said about the brand', untrusted=True)
def get_brand_facts(ctx, args: Facts):
    """The facts, claims and writing rules that a person approved. Read this before you write or change any text for the website, a product or a campaign."""
    rows = BrandFact.objects.all()
    rows = rows if args.include == 'all' else rows.filter(status=args.include)
    if args.topic:
        rows = rows.filter(topic__icontains=args.topic)
    waiting = BrandFact.objects.filter(status=S.PROPOSED).count()
    return {'rule': RULE, 'facts': [_row(f) for f in rows[:300]], 'waiting_for_a_decision': waiting,
            'actions': possible(ctx, Action(tool='propose_brand_facts', needs=['facts']),
                                Action(tool='decide_brand_facts', needs=['fact_ids', 'decision'], why_not='' if rows.exists() or waiting else 'There are no facts yet.'))}


class NewFact(Args):
    kind: Literal['fact', 'claim', 'voice', 'never', 'missing'] = Field(description='claim: anything a customer could ask proof for (numbers, guarantees, "the best"). voice: how we write. never: what must not be said or shown. missing: something customers ask that nobody has confirmed')
    text: str = Field(min_length=5, max_length=500, description='One sentence, one statement')
    topic: str = Field('', max_length=80, description='For example the name of a product')
    source: str = Field(min_length=3, max_length=300, description='Where it comes from: the page, the document, or "said by the user in this chat"')
    replaces: int | None = Field(None, ge=1, description='fact_id of an approved one that this wording replaces')


class NewFacts(Args):
    facts: list[NewFact] = Field(min_length=1, max_length=30)


@capability('propose_brand_facts', scope='cms:write', title='Propose brand facts', risk=WRITE)
def propose_brand_facts(ctx, args: NewFacts):
    """Write down facts for a person to approve. Only what the user said or what stands on the website or in a document: never something you concluded or know from
    elsewhere. Nothing is approved by this. The user decides on the page Brand facts, or with decide_brand_facts."""
    old = {f.replaces for f in args.facts if f.replaces}
    known = set(BrandFact.objects.filter(pk__in=old, status=S.APPROVED).values_list('pk', flat=True))
    if old - known:
        raise ToolError('not_found', f'There is no approved fact {min(old - known)} to replace.')
    made = [(brand.propose(ctx.user, f.kind, f.text, f.topic, f.source, BrandFact(pk=f.replaces) if f.replaces else None)) for f in args.facts]
    return Outcome(data={'new': [_row(f) for f, new in made if new], 'known_already': [_row(f) for f, new in made if not new]}, resource='brand-facts',
                   warnings=['They must not be used in texts until a person approves them.'])


class Decision(Args):
    fact_ids: list[int] = Field(min_length=1, max_length=30)
    decision: Literal['approved', 'rejected', 'retired'] = Field(description='retired: it was approved but is no longer true')


def _decide_preview(ctx, args):
    rows = {f.pk: f for f in BrandFact.objects.filter(pk__in=args.fact_ids)}
    if missing := set(args.fact_ids) - set(rows):
        raise ToolError('not_found', f'There is no fact {min(missing)}.')
    for f in rows.values():
        if reason := brand.why_not(f, args.decision):
            raise ToolError('conflict', f'{f.text}: {reason}')
    chosen = [rows[i] for i in dict.fromkeys(args.fact_ids)]
    return Preview(summary=f'Brand facts: {len(chosen)} {args.decision}', state=[[f.pk, f.text, f.status, f.replaces_id] for f in chosen],
                   changes=[Change(field=f'{f.get_kind_display()}{": " + f.topic if f.topic else ""}', before=f'{f.text} ({f.get_status_display()}; source: {f.source or "not given"})', after=S(args.decision).label) for f in chosen],
                   warnings=['Approve only what is true and what you could prove to a customer.'] if args.decision == 'approved' else [])


@capability('decide_brand_facts', scope='cms:publish', title='Approve or refuse brand facts', risk=SENSITIVE, preview=_decide_preview)
def decide_brand_facts(ctx, args: Decision):
    """Ask a person to approve, refuse or retire facts. The person sees every sentence with its source on the approval page."""
    done = [brand.decide(ctx.user, pk, args.decision) for pk in dict.fromkeys(args.fact_ids)]
    return Outcome(data={'facts': [_row(f) for f in done]}, resource='brand-facts')


# ---------------------------------------------------------------- pictures

@capability('list_image_folders', scope='media:read', title='List picture folders')
def list_image_folders(ctx, args: Args):
    """The folders of the image library with the number of pictures in each. list_images shows one folder with `folder`."""
    rows = UploadedImage.objects.values('category').annotate(n=Count('pk')).order_by('category')
    return {'folders': [{'folder': r['category'], 'images': r['n']} for r in rows]}


class Move(Args):
    image_ids: list[int] = Field(min_length=1, max_length=50)
    folder: str = Field(min_length=2, max_length=60, pattern=r'^[-\w ]+$', description='An existing folder or a new one, for example product photos, logos, scenes')


@capability('move_images', scope='media:manage', title='Move pictures to a folder', risk=WRITE)
def move_images(ctx, args: Move):
    """Sort pictures of the library into a folder. Their addresses stay, so nothing changes on the website."""
    before = {r.pk: r.category for r in UploadedImage.objects.filter(pk__in=args.image_ids)}
    if missing := set(args.image_ids) - set(before):
        raise ToolError('not_found', f'There is no image {min(missing)}.')
    for pk in before:
        ctx.call(RetrieveImage, method='PATCH', data={'category': args.folder.strip()}, pk=pk)
    return Outcome(data={'folder': args.folder.strip(), 'images': len(before)}, resource='images', changes=[Change(field=f'image {pk}', before=was, after=args.folder.strip()) for pk, was in before.items()],
                   recovery='Move them back to the folders named in changes.')


GUESS = {'width': 35, 'centre': 50, 'bottom': 75}
LOOK_FIRST = ('Look at the picture in this answer before you show it to the user. Does the product stand wholly on ONE surface (or hang on the wall), at a believable size, not half '
              'in front of an edge or in the air? If not, call the tool again with better numbers and delete the poor one with delete_image. When it is right and the user likes it, keep the '
              'numbers with the scene: update_image_details with product_place. The product itself was not redrawn. Is this a way it is really used? Then ask the user.')


class Place(Args):
    scene_image_id: int = Field(ge=1, description='A picture from the library WITHOUT the product: an empty wall, a shelf, a table')
    width_percent: int | None = Field(None, ge=5, le=95, description='Width of the product, in percent of the scene. Leave the three numbers out to use the place kept with the scene')
    centre_percent: int | None = Field(None, ge=0, le=100, description='Middle of the product from the left')
    bottom_percent: int | None = Field(None, ge=5, le=100, description='Lower edge of the product from the top: where it stands or hangs')
    shadow: Literal['none', 'stands', 'hangs'] = Field('stands', description='A soft shadow under it (stands) or behind it (hangs). Only a use the product really has')
    alt_text: str = Field(min_length=3, max_length=255, description='What the finished picture shows')


class Cutout(Place):
    product_image_id: int = Field(ge=1, description='The product on a transparent background, from the library')


def stored(pk):
    row = UploadedImage.objects.filter(pk=pk).first()
    if row is None:
        raise ToolError('not_found', f'There is no image {pk}. Use list_images.')
    with row.image.open('rb') as f:
        return f.read()


def placed(ctx, args, product, source):
    """Put the untouched product onto the scene, save the picture in the library, and show it."""
    scene = stored(args.scene_image_id)
    kept = UploadedImage.objects.get(pk=args.scene_image_id).product_place or {}
    asked = {'width': args.width_percent, 'centre': args.centre_percent, 'bottom': args.bottom_percent}
    place = {k: v if v is not None else kept.get(k, GUESS[k]) for k, v in asked.items()}
    guessed = [f'{k}_percent' for k, v in asked.items() if v is None and k not in kept]
    data, facts = files.place(scene, product, place['width'], place['centre'], place['bottom'], args.shadow)
    upload = SimpleUploadedFile(f'scene-{secrets.token_hex(6)}.jpg', data, content_type='image/jpeg')
    saved = ctx.call(UploadedImageViewSet, method='POST', data={'category': 'composed', 'alt_text': args.alt_text, 'caption': f'Made from {source} on image {args.scene_image_id}'}, files={'image': upload})
    return Outcome(data={'image_id': saved['id'], 'image_url': saved.get('image_url'), 'folder': 'composed', **facts,
                         'place': {f'{k}_percent': v for k, v in place.items()}, 'place_guessed': guessed,
                         'made_of': {'product': source, 'scene_image_id': args.scene_image_id}}, image=files.for_the_model(data), resource=f'image:{saved["id"]}',
                   warnings=[([f'NOT READY to show: {", ".join(guessed)} was only a guess; nobody has looked at this scene. '] if guessed else [''])[0] + LOOK_FIRST],
                   recovery='Delete it with delete_image.')


@capability('place_product_on_scene', scope='media:manage', title='Put a product picture onto a scene', risk=WRITE, picture=True, untrusted=True)
def place_product_on_scene(ctx, args: Cutout):
    """A new picture from two real ones: the product cut out on a transparent background, and an empty scene. The product is only made smaller, never redrawn, so
    it keeps its exact shape, colours and screen. Use this instead of generating a picture of the product. You may generate the empty scene yourself, without the
    product, and save it with save_chat_image. The result goes to the folder `composed`; it shows nowhere until it is used."""
    return placed(ctx, args, stored(args.product_image_id), f'image {args.product_image_id}')
