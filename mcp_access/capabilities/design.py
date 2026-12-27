"""The look of the website: colours, fonts, and per block how much space it has and how large its headline is. All of it is the CMS block `site-look`,
so publish_content, discard_drafts and restore_content_revision work as for a text. What may be changed is decided by the project (api/look.py)."""
from typing import Literal

from pydantic import Field, model_validator

from api import look
from api.models import ComponentData
from api.utils import deep_merge
from api.views import ComponentDataView

from .. import eyes
from ..actions import Action, possible
from ..registry import DRAFT, Args, capability
from ..results import Outcome, ToolError
from ..tokens import digest
from .content import NO_DRAFT, all_blocks, changes_between

OFF = 'Changing the look is not set up on this website (settings.SITE_LOOK, MCP_GUIDE.md "The look"). Texts, pictures and sections can still be changed.'


def _state():
    if look.spec() is None:
        raise ToolError('external_service_unavailable', OFF)
    row = ComponentData.objects.filter(name=look.NAME).first() or ComponentData(name=look.NAME)
    return row, deep_merge(look.defaults(), row.data or {}), deep_merge(look.defaults(), row.draft_data) if row.draft_data else None


def _next(ctx, version, history):
    name = {'name': look.NAME}
    return possible(ctx, Action(tool='change_design', note='Give at least one colour, font or block setting'),
                    Action(tool='publish_content', arguments={**name, 'draft_version': version}, why_not='' if version else NO_DRAFT),
                    Action(tool='restore_content_revision', arguments=name, needs=['revision_id'], note='revision_id from get_content_history with name site-look',
                           why_not='' if history else 'The look was never changed, so there is no earlier version.'))


@capability('get_design', scope='cms:read', title='See the colours, fonts and spacing')
def get_design(ctx, args: Args):
    """The colours and fonts of the website and what each is used for, how well text reads on them, the blocks with a spacing or headline size of their own,
    and what may be changed. Anything else about the design (layout, new sections, animations) needs a developer: say so."""
    row, now, draft = _state()
    s, version = look.spec(), digest(row.draft_data) if row.draft_data else None

    def rows(group):
        return {k: {'name': v['label'], 'now': now[group][k], 'design': v['default'], **({'draft': draft[group][k]} if draft and draft[group][k] != now[group][k] else {}),
                    'used_for': v.get('used_for', ''), **({'choices': list(v['choices'])} if 'choices' in v else {'changeable': bool(v['css'])})} for k, v in s[group].items()}
    return {'colours': rows('colours'), 'fonts': rows('fonts'), 'blocks': now['blocks'], 'blocks_draft': draft['blocks'] if draft else None,
            'text_on_colour': [{'text': a, 'on': b, 'contrast': c, 'at_least': least} for a, b, c, least in look.readable(now['colours'])],
            'block_choices': {'screens': look.SCREENS, 'space': look.SPACE, 'headline': look.HEADLINE}, 'draft_version': version,
            'actions': _next(ctx, version, bool(row.pk and row.revisions.exists()))}


class BlockLook(Args):
    block: str = Field(min_length=1, max_length=255, pattern=r'^[-\w]+$', description='Block name from list_content or view_page, or section-<number>')
    screens: Literal['all', 'phone', 'wide'] = Field('all', description='wide: tablets and computers')
    space: Literal['tight', 'normal', 'roomy'] | None = Field(None, description='All distances inside the block together')
    headline: Literal['smaller', 'normal', 'larger', 'largest'] | None = None


class Design(Args):
    colours: dict[str, str] = Field({}, max_length=40, description='{key from get_design: "#RRGGBB"}')
    fonts: dict[str, str] = Field({}, max_length=10, description='{key from get_design: one of its choices}')
    blocks: list[BlockLook] = Field([], max_length=30)

    @model_validator(mode='after')
    def something(self):
        if not (self.colours or self.fonts or self.blocks):
            raise ValueError('give at least one colour, font or block setting')
        if any(b.space is None and b.headline is None for b in self.blocks):
            raise ValueError('give space or headline for every block')
        return self


@capability('change_design', scope='cms:write', title='Change the look (draft)', risk=DRAFT)
def change_design(ctx, args: Design):
    """Save new colours, fonts, spacing or headline sizes as a DRAFT. Visitors see nothing until publish_content with name `site-look`. A colour or font changes
    on EVERY page, so look at two or three different pages with preview_draft before you show the user. To go back to the design use the values `design` in
    get_design, and `normal` for a block. Text that would become hard to read is refused."""
    row, now, draft = _state()
    known = {b['name'] for b in all_blocks()}
    if unknown := [b.block for b in args.blocks if b.block not in known and not b.block.removeprefix('section-').isdigit()]:
        raise ToolError('invalid_input', f'No block is called {", ".join(unknown)}. Use list_content.')
    blocks = {}
    for b in args.blocks:
        chosen = {k: v for k, v in (('space', b.space), ('headline', b.headline)) if v is not None}
        for screen in look.SCREENS if b.screens == 'all' else [b.screens]:
            blocks.setdefault(b.block, {}).setdefault(screen, {}).update(chosen)
    patch = {k: v for k, v in (('colours', {k: v.upper() for k, v in args.colours.items()}), ('fonts', args.fonts), ('blocks', blocks)) if v}
    if wrong := look.errors(deep_merge(draft or now, patch), row.data):
        raise ToolError('invalid_input', ' '.join(f'{k}: {v}' for k, v in wrong.items()))
    saved = ctx.call(ComponentDataView, method='PATCH', query={'mode': 'draft'}, data=patch, name=look.NAME)
    version = digest(saved)
    path = next((b['pages'][0] for b in all_blocks() if args.blocks and b['name'] == args.blocks[0].block and b['pages']), '/')
    ask = {'path': path, 'block': args.blocks[0].block} if args.blocks else {'path': path}
    return Outcome(data={'draft_version': version, 'actions': _next(ctx, version, bool(row.pk and row.revisions.exists())),
                         **({'next': {'tool': 'preview_draft', 'arguments': ask, 'why': 'Look at it on phone, tablet and desktop before you ask the user to publish.'}} if eyes.is_on() else {})},
                   resource=f'content:{look.NAME}', changes=changes_between(now, deep_merge(look.defaults(), saved)), recovery='discard_drafts with names ["site-look"] removes this draft.')
