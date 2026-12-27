"""Editable content: read, draft, publish, restore. Every edit is a draft; `mode=draft` is fixed here, never an input."""
from typing import Any, Literal

from pydantic import Field

from api import product_facts, site_collections
from api.collection_views import CollectionEntriesView, CollectionEntryDetailView
from api.draft_views import DraftDiscardView, DraftListView, DraftPublishView
from api.builtin_content import original, shown
from api.launch_check import _strings
from api.models import BuiltInContent, ComponentData, DynamicSection, PageSEO
from api.section_views import (BlogSectionAddView, BlogSectionDetailView, BlogSectionMediaUploadView, BlogSectionListView, BlogSectionReorderView, SectionAddView, SectionDetailView,
                               SectionListView, SectionMediaUploadView, SectionReorderView, SectionSchemaView, _get_host, publish_blocking_reason)
from api.utils import deep_merge
from api.views import ComponentDataView, ComponentHistoryView, ComponentRevertView, ComponentSchemaListView
from django.core.cache import cache
from django.db import transaction

from .. import eyes
from ..actions import Action, possible
from ..registry import DRAFT, WRITE, Args, OnceArgs, capability
from ..results import Change, Outcome, ToolError
from ..tokens import digest

NAME = Field(min_length=1, max_length=255, pattern=r'^[-\w]+$', description='Block name from list_content')
NO_DRAFT = 'This block has no draft to publish.'
NO_PAGE_DRAFTS = 'This page has no drafts to publish.'
NO_PAGE = 'The CMS has no page "{}". Use list_pages.'
SECTION_VIEWS = {'cms_page': (SectionListView, SectionDetailView, SectionReorderView), 'article': (BlogSectionListView, BlogSectionDetailView, BlogSectionReorderView)}


def changes_between(before, after, path=''):
    """Field-by-field differences. A list is one field, as it is in the CMS."""
    if isinstance(before, dict) and isinstance(after, dict):
        out = []
        for key in [*before, *(k for k in after if k not in before)]:
            out += changes_between(before.get(key), after.get(key), f'{path}.{key}' if path else str(key))
        return out
    return [] if before == after else [Change(field=path, before=before, after=after)]


def _fits(before, after, path):
    """A design expects the kind of value it has: text for text, a list of cards for a list of cards. Anything else could break the page."""
    kind = lambda v: 'number' if isinstance(v, (int, float)) and not isinstance(v, bool) else type(v).__name__  # noqa: E731
    if before is None or after is None:
        return
    if kind(before) != kind(after):
        names = {'str': 'text', 'dict': 'a group of fields', 'list': 'a list', 'bool': 'true or false', 'number': 'a number'}
        raise ToolError('invalid_input', f'{path} must stay {names.get(kind(before), kind(before))}. Use the shape get_content returned.')
    if isinstance(before, dict):
        for key in set(before) & set(after):
            _fits(before[key], after[key], f'{path}.{key}')
    elif isinstance(before, list) and before:
        for n, item in enumerate(after):
            _fits(before[min(n, len(before) - 1)], item, f'{path}.{n}')


def _squash(text):
    return ''.join(str(text).lower().replace('’', "'").replace('“', '"').replace('”', '"').split())


def _texts(value, path=''):
    if isinstance(value, dict):
        for key, v in value.items():
            yield from _texts(v, f'{path}.{key}' if path else str(key))
    elif isinstance(value, list):
        for n, v in enumerate(value):
            yield from _texts(v, f'{path}.{n}')
    elif isinstance(value, str):
        yield path, _squash(value)


def index_words(value):
    """All words of a value as one squashed text, and which field each piece of it comes from."""
    whole, spans = '', []
    for path, text in _texts(value):
        spans.append((len(whole), len(whole) + len(text), path))
        whole += text
    return whole, spans


def find_words(value, needle):
    """The fields that hold these words. A sentence on the page is often stored in pieces ("Every day" + "matters."), so
    neighbouring fields are read as one text, without regard to spaces and capitals."""
    return find_in(index_words(value), needle)


def find_in(index, needle):
    """find_words for a value that is searched many times: index_words(value) once."""
    (whole, spans), needle = index, _squash(needle)
    at, found = whole.find(needle) if needle else -1, []
    while at >= 0 and len(found) < 20:
        found += [p for start, end, p in spans if start < at + len(needle) and end > at and p not in found]
        at = whole.find(needle, at + 1)
    return found


def fields_inside(index, text):
    """The other way round: a line on the page that holds the whole text of fields, and words that are no field at all (written into the
    design). Returns (fields, those other words)."""
    (whole, spans), words = index, text.split()
    squashed, at, covered, fields = _squash(text), 0, set(), []
    for start, end, path in spans:
        piece = whole[start:end]
        found = squashed.find(piece, at) if len(piece) >= 3 else -1
        if found >= 0:
            at = found + len(piece)
            covered |= set(range(found, at))
            fields.append(path)
    left, n = [], 0
    for word in words:
        size = len(_squash(word))
        if not covered >= set(range(n, n + size)):
            left.append(word)
        n += size
    return (fields, ' '.join(left)) if fields and len(covered) * 2 >= len(squashed) else ([], '')


HEADLINES = 7 * 24 * 3600


def _headlines_key(name, published):
    return f'mcp-headlines:{name}:{digest(published)}'


def headlines_of(block, published):
    """The headlines visitors see in this block, each with ALL the fields that make it up. Looks at the page once per text; [] when that is not possible."""
    key, page = _headlines_key(block, published), _page_of(block)
    known = cache.get(key)
    if known is None and eyes.is_on() and page:
        try:
            seen = eyes.look('read', page, device='desktop', block=block)
        except ToolError:
            return []
        known = headlines(seen['text'], block, index_words(published))
        cache.set(key, known, HEADLINES)
    return known or []


def headlines(lines, block, index):
    whole = {t['headline']: t['whole'] for t in lines if t.get('whole') and block in t['blocks']}
    out = []
    for text in whole.values():
        fields, fixed = find_in(index, text), ''
        if not fields:
            fields, fixed = fields_inside(index, text)
        if fields:
            out.append({'visitors_read': text, 'fields': fields, **({'words_fixed_in_the_design': fixed} if fixed else {})})
    return out


def _half_a_headline(row, changes):
    """What to say when a change touches a part of a headline. Uses only what is known already."""
    said = []
    for h in cache.get(_headlines_key(row.name, shown(row.name, row.data))) or []:
        touched = [f for f in h['fields'] if any(f == c.field or f.startswith(c.field + '.') for c in changes)]
        rest = [f for f in h['fields'] if f not in touched]
        if touched and (rest or h.get('words_fixed_in_the_design')):
            other = f'the fields {", ".join(rest)}' if rest else f'the words "{h["words_fixed_in_the_design"]}", which are part of the design'
            said.append(f'{", ".join(touched)} is only one part of a headline. Visitors read: "{h["visitors_read"]}". The rest comes from {other}. Read the whole headline again with preview_draft before publishing.')
    return said


def _not_the_shops(changes):
    facts = product_facts.current()
    wrong = [w for c in changes for _, text in _strings(c.after) for w in product_facts.contradictions(text, facts)] if facts else []
    return [f'This contradicts the shop: {", ".join(wrong)}. Ask the user, or write it without the number: the page shows the real price and date.'] if wrong else []


def all_blocks():
    """Every editable block of the designed pages: built into the design, saved, or both. `edited`: visitors or a draft have other words
    than the design. A block that was changed and put back is not edited."""
    design = {b.name: b for b in BuiltInContent.objects.all()}
    saved = {c.name: c for c in ComponentData.objects.all()}
    out = []
    for name in sorted({*design, *saved}):
        b, c = design.get(name), saved.get(name)
        words = b.data if b else {}
        live = deep_merge(words, (c.draft_data or c.data) if c else {})
        out.append({'name': name, 'label': b.label if b else '', 'pages': b.paths if b else [], 'words': live, 'published': deep_merge(words, (c.data or {}) if c else {}), 'edited': live != words,
                    'has_draft': bool(c and c.draft_data), 'updated_at': c.updated_at if c else None})
    return out


class Search(Args):
    search: str = Field('', max_length=300, description='Words seen on the website, copied as they are, or part of a block name')
    page: str = Field('', max_length=255, description='Only the blocks on this page, for example /about')


@capability('list_content', scope='cms:read', title='List editable content')
def list_content(ctx, args: Search):
    """Find where a text on the website lives: search with the words the user sees, and `found_in` names the block and its fields.
    Without a search: the editable blocks of the designed pages (hero, footer, …). With `page`: also what can be done with that page.
    A block missing here was never opened in the website's editor: ask the user to open its page once while signed in."""
    needle, page, out = args.search.lower().strip(), args.page.rstrip('/') or args.page, []
    for b in all_blocks():
        if page and page not in [p.rstrip('/') or p for p in b['pages']]:
            continue
        found = find_words(b['words'], needle)
        if needle and needle not in f'{b["name"]} {b["label"]}'.lower() and not found:
            continue
        out.append({**{k: b[k] for k in ('name', 'label', 'edited', 'has_draft', 'updated_at')}, 'pages': b['pages'][:5], 'on_pages': len(b['pages']),
                    **({'found_in': found} if needle else {}), 'fields': sorted(b['words'])[:40]})
    return {'count': len(out), 'blocks': out[:200], 'more': max(0, len(out) - 200), **({'actions': _page_actions(ctx, page, bool(out))} if page else {})}


def page_seo_row(path):
    """The saved search settings of a page: the home page is stored as "", "/" or "home" depending on the site."""
    clean = path.strip('/')
    return PageSEO.objects.filter(path__in=[clean] if clean else ['', '/', 'home']).first()


def _page_actions(ctx, page, blocks):
    built = _get_host('content', page) or (_get_host('blog', page.split('/')[-1]) if page.startswith('/blog/') else None)
    actions = [
        Action(tool='update_content_draft', needs=['name', 'changes'], note='name: one of these blocks; read it with get_content first', why_not='' if blocks else 'No text block of this page is known.'),
        Action(tool='update_page_seo', arguments={'path': page}, needs=['title', 'description'], note='One of them is enough; other fields are possible too',
               why_not='' if page_seo_row(page) else NO_PAGE.format(page))]
    if built is None:
        actions.append(Action(tool='add_section', why_not='A designed page: its layout is developer work. Only its texts, pictures and search settings can be changed here.'))
    else:
        actions.append(Action(tool='get_page_sections', arguments={'kind': 'article', 'key': built.slug} if hasattr(built, 'slug') else {'kind': 'cms_page', 'key': built.path},
                              note='Shows the sections of this page and what can be done with them'))
    return possible(ctx, *actions)


class Block(Args):
    name: str = NAME


def _block(name):
    """The stored block, or an empty one that shows the text built into the design."""
    row = ComponentData.objects.filter(name=name).first()
    if row is None and original(name):
        row = ComponentData(name=name)
    if row is None:
        raise ToolError('not_found', f'No block is called "{name}". Use list_content. A new block is known once its page was opened in the website\'s editor.')
    return row


@capability('get_content', scope='cms:read', title='Read a content block')
def get_content(ctx, args: Block):
    """One block: what visitors see now, the draft if there is one, the draft_version that publish_content needs, and what can be done now.
    `headlines`: a headline is often stored in several fields; change all of them together."""
    row = _block(args.name)
    version, name = digest(row.draft_data) if row.draft_data else None, {'name': row.name}
    actions = [Action(tool='update_content_draft', arguments=name, needs=['changes']),
               Action(tool='publish_content', arguments={**name, 'draft_version': version}, why_not='' if version else NO_DRAFT),
               Action(tool='restore_content_revision', arguments=name, needs=['revision_id'], note='revision_id from get_content_history',
                      why_not='' if row.pk and row.revisions.exists() else 'This block was never changed, so there is no earlier version.')]
    if version:
        actions.append(Action(tool='discard_drafts', arguments={'names': [row.name]}))
    return {'actions': possible(ctx, *actions), 'name': row.name, 'published': shown(row.name, row.data), 'draft': shown(row.name, row.draft_data) if row.draft_data else None, 'schema_key': row.schema_key,
            'draft_version': version, 'headlines': headlines_of(row.name, shown(row.name, row.data))}


@capability('get_content_schemas', scope='cms:read', title='Field rules for content')
def get_content_schemas(ctx, args: Args):
    """The field rules known for content blocks (names, types, required fields)."""
    return ctx.call(ComponentSchemaListView)


class DraftBlock(Block):
    changes: dict[str, Any] = Field(min_length=1, description=(
        'Only the fields to change, in the shape get_content returned. Nested objects are merged. A LIST replaces the whole list, so send it complete.'))
    allow_new_fields: bool = Field(False, description='Only when the user really wants a field the block does not have yet')


@capability('update_content_draft', scope='cms:write', title='Change content (draft)', risk=DRAFT)
def update_content_draft(ctx, args: DraftBlock):
    """Save changes to a content block as a DRAFT. Visitors see nothing until publish_content. Read the block first. Facts and claims only from get_brand_facts."""
    row = _block(args.name)
    if 'schema_key' in args.changes:
        raise ToolError('invalid_input', 'schema_key cannot be changed here.')
    current = shown(row.name, row.draft_data or row.data)
    unknown = sorted(set(args.changes) - set(current))
    if unknown and not args.allow_new_fields:
        raise ToolError('invalid_input', f'This block has no field called {", ".join(unknown)}. Its fields: {", ".join(sorted(current))}.')
    for key in set(args.changes) & set(current):
        _fits(current[key], args.changes[key], key)
    draft = ctx.call(ComponentDataView, method='PATCH', query={'mode': 'draft'}, data=args.changes, name=args.name)
    return Outcome(data={'name': args.name, 'draft': shown(args.name, draft), 'draft_version': digest(draft)}, resource=f'content:{args.name}',
                   changes=(changes := changes_between(shown(row.name, row.data), shown(row.name, draft))), warnings=[*_half_a_headline(row, changes), *_not_the_shops(changes)], recovery='discard_drafts removes this draft.')


@capability('list_drafts', scope='cms:read', title='List unpublished changes')
def list_drafts(ctx, args: Args):
    """Everything waiting to be published, with the exact differences from what visitors see."""
    out = ctx.call(DraftListView)
    out['differences'] = {c.name: [x.model_dump() for x in changes_between(shown(c.name, c.data), shown(c.name, c.draft_data))]
                          for c in ComponentData.objects.filter(status='draft').exclude(draft_data={})[:50]}
    return out


def _page_of(name):
    """One page that shows this block."""
    paths = BuiltInContent.objects.filter(name=name).values_list('paths', flat=True).first()
    return paths[0] if paths else ''


def _address(kind, key):
    return f'/blog/{key}' if kind == 'article' else '/' + key.strip('/')


class PublishBlock(Block):
    draft_version: str = Field(min_length=64, max_length=64, description='From update_content_draft or get_content: proves which text is being published')


@capability('publish_content', scope='cms:publish', title='Publish content', risk=WRITE)
def publish_content(ctx, args: PublishBlock):
    """Put one block's draft on the live website. Show the user the changes first. Refused if the draft changed meanwhile."""
    with transaction.atomic():
        row = ComponentData.objects.select_for_update().filter(name=args.name).first()
        if row is None or not row.draft_data:
            raise ToolError('conflict', NO_DRAFT)
        if digest(row.draft_data) != args.draft_version:
            raise ToolError('conflict', 'The draft was changed by someone since you read it. Read it again and show the user the current text.')
        before = row.data
        ctx.call(DraftPublishView, method='POST', data={'components': [args.name], 'hosts': []})
        row.refresh_from_db()
        if row.draft_data or digest(row.data) != args.draft_version:
            raise ToolError('internal_error', 'The change could not be confirmed as published.')
        previous = row.revisions.filter(data=before or original(row.name)).first()
    changes = changes_between(shown(row.name, before), shown(row.name, row.data))
    return Outcome(data={'name': args.name, 'published': shown(row.name, row.data), **eyes.next_step(ctx, _page_of(args.name), changes)}, resource=f'content:{args.name}', changes=changes,
                   recovery=(f'restore_content_revision with revision_id {previous.pk} brings the earlier version back.' if previous else 'Edit the block again to go back.'),
                   warnings=['Pages refresh within about a minute.'])


class Discard(Args):
    names: list[str] = Field(min_length=1, max_length=50, description='The blocks whose drafts to throw away')


@capability('discard_drafts', scope='cms:write', title='Discard drafts', risk=WRITE)
def discard_drafts(ctx, args: Discard):
    """Throw away the drafts of the named blocks. The live website does not change. The text stays in the block's history."""
    done = ctx.call(DraftDiscardView, method='POST', data={'components': args.names, 'hosts': []})
    return Outcome(data=done, resource='content:' + ','.join(done['components'])[:150])


@capability('get_content_history', scope='cms:read', title='History of a content block')
def get_content_history(ctx, args: Block):
    """Earlier versions of a block, newest first, with who saved each one."""
    return ctx.call(ComponentHistoryView, name=args.name)


class Restore(Block):
    revision_id: int = Field(ge=1, description='id from get_content_history')


@capability('restore_content_revision', scope='cms:publish', title='Restore an earlier version', risk=WRITE)
def restore_content_revision(ctx, args: Restore):
    """Put an earlier version of a block back on the LIVE website at once. The current version stays in the history."""
    row = ComponentData.objects.filter(name=args.name).first()
    before = row.data if row else {}
    after = ctx.call(ComponentRevertView, method='POST', name=args.name, revision_id=args.revision_id)
    changes = changes_between(before, after)
    return Outcome(data={'name': args.name, 'published': after, **eyes.next_step(ctx, _page_of(args.name), changes)}, resource=f'content:{args.name}', changes=changes,
                   recovery='Every version stays in get_content_history and can be restored the same way.')


# ---------------------------------------------------------------- CMS pages and articles made of sections

class Host(Args):
    kind: Literal['cms_page', 'article']
    key: str = Field(min_length=1, max_length=255, description='sections_key from list_pages')


@capability('get_page_sections', scope='cms:read', title='Read a page\'s sections')
def get_page_sections(ctx, args: Host):
    """The sections of a CMS page or article, in order, including drafts and hidden ones, and what can be done now."""
    host = _get_host('blog' if args.kind == 'article' else 'content', args.key)
    if host is None:
        raise ToolError('not_found', 'There is no such page. Use sections_key and kind from list_pages; designed pages use list_content instead.')
    sections = ctx.call(SECTION_VIEWS[args.kind][0], key=args.key)
    version = _drafts_version(_page_drafts(ctx, args))
    return {'status': host.status, 'sections': sections, 'draft_version': version, 'actions': possible(ctx, *_section_actions(args, host, sections, version))}


def _entry(args, host):
    """(collection, slug) when this page is an entry of a collection."""
    for key, cfg in site_collections.all_collections().items():
        if (cfg['hostKind'] == 'blog') == (args.kind == 'article'):
            slug = site_collections.entry_slug(cfg, host)
            if site_collections.get_entry(cfg, slug) == host:
                return key, slug
    return None, None


def _section_actions(args, host, sections, version):
    page, ids = {'kind': args.kind, 'key': args.key}, [s['id'] for s in sections]
    pictures = [s['id'] for s in sections if s.get('media')]
    empty = '' if ids else 'This page has no sections yet.'
    actions = [
        Action(tool='update_section_draft', arguments=page, needs=['section_id', 'changes'], choices={'section_id': ids}, why_not=empty),
        Action(tool='publish_page_drafts', arguments={**page, 'draft_version': version}, why_not='' if version else NO_PAGE_DRAFTS),
        Action(tool='set_section_visibility', arguments=page, needs=['section_id', 'visible'], choices={'section_id': ids}, why_not=empty),
        Action(tool='reorder_sections', arguments=page, needs=['section_ids'], why_not='' if len(ids) > 1 else 'There is nothing to reorder.'),
        Action(tool='set_section_image', arguments=page, needs=['section_id', 'slot', 'image_id'], choices={'section_id': pictures},
               why_not='' if pictures else 'No section of this page has a place for a picture.'),
        Action(tool='add_section', arguments=page, needs=['section_type', 'content', 'idempotency_key'], note='The new section stays hidden until it is shown')]
    collection, slug = _entry(args, host)
    if collection:
        live = host.status == 'published'
        blocked = None if live else publish_blocking_reason(host)
        actions.append(Action(tool='set_entry_published', arguments={'collection': collection, 'slug': slug, 'published': not live}, why_not=blocked['detail'] if blocked else ''))
    return actions


@capability('get_section_types', scope='cms:read', title='Section types')
def get_section_types(ctx, args: Args):
    """Which section types exist and which fields each one has."""
    return ctx.call(SectionSchemaView)


class DraftSection(Host):
    section_id: int = Field(ge=1)
    changes: dict[str, Any] = Field(min_length=1, description='Only the fields to change. Nested objects are merged; a list replaces the whole list.')


def _sections(ctx, args):
    """The page's own sections, found through the page, so an id from another page is refused."""
    ids = [s['id'] for s in ctx.call(SECTION_VIEWS[args.kind][0], key=args.key)]
    return {s.pk: s for s in DynamicSection.objects.filter(pk__in=ids).order_by('order')}


def _section(ctx, args):
    row = _sections(ctx, args).get(args.section_id)
    if row is None:
        raise ToolError('not_found', 'There is no such section on this page.')
    return row


def _page_drafts(ctx, args):
    return [s for s in _sections(ctx, args).values() if s.draft_content is not None]


def _drafts_version(drafts):
    return digest({str(s.pk): s.draft_content for s in drafts}) if drafts else None


@capability('update_section_draft', scope='cms:write', title='Change a section (draft)', risk=DRAFT)
def update_section_draft(ctx, args: DraftSection):
    """Save changes to one section as a DRAFT. Visitors see nothing until publish_page_drafts."""
    row = _section(ctx, args)
    base = row.draft_content if row.draft_content is not None else row.content
    unknown = sorted(set(args.changes) - set(base or {}))
    if unknown:
        raise ToolError('invalid_input', f'This section has no field called {", ".join(unknown)}. Its fields: {", ".join(sorted(base or {}))}.')
    # The view replaces a section's content as a whole, so send the merged result.
    merged = deep_merge(base or {}, args.changes)
    ctx.call(SECTION_VIEWS[args.kind][1], method='PATCH', query={'mode': 'draft'}, data={'content': merged}, key=args.key, pk=args.section_id)
    return Outcome(data={'section_id': args.section_id, 'draft': merged, 'draft_version': _drafts_version(_page_drafts(ctx, args))}, resource=f'{args.kind}:{args.key}#{args.section_id}', changes=changes_between(row.content, merged))


class PublishPage(Host):
    draft_version: str = Field(min_length=64, max_length=64, description='From get_page_sections or the last update_section_draft')


@capability('publish_page_drafts', scope='cms:publish', title='Publish a page\'s drafts', risk=WRITE)
def publish_page_drafts(ctx, args: PublishPage):
    """Put every drafted section of ONE page or article on the live website. Show the user the changes first.
    Refused if a draft changed meanwhile."""
    with transaction.atomic():
        drafts = _page_drafts(ctx, args)
        list(DynamicSection.objects.select_for_update().filter(pk__in=[s.pk for s in drafts]))
        drafts = _page_drafts(ctx, args)
        if not drafts:
            raise ToolError('conflict', NO_PAGE_DRAFTS)
        if _drafts_version(drafts) != args.draft_version:
            raise ToolError('conflict', 'A draft changed since you read it. Read the page again and show the user the current text.')
        changes = [c for s in drafts for c in changes_between(s.content, s.draft_content, f'section {s.pk}')]
        done = ctx.call(DraftPublishView, method='POST', data={'components': [], 'hosts': [{'kind': 'blog' if args.kind == 'article' else 'content', 'key': args.key}]})
    return Outcome(data={**done, **eyes.next_step(ctx, _address(args.kind, args.key), changes)}, resource=f'{args.kind}:{args.key}', changes=changes,
                   warnings=['Sections have no version history: the previous text is only in the changes listed here.', 'Pages refresh within about a minute.'])


class SectionVisible(Host):
    section_id: int = Field(ge=1)
    visible: bool


@capability('set_section_visibility', scope='cms:publish', title='Show or hide a section', risk=WRITE)
def set_section_visibility(ctx, args: SectionVisible):
    """Show or hide one section on the LIVE website at once. Its content is kept."""
    before = _section(ctx, args).status
    after = ctx.call(SECTION_VIEWS[args.kind][1], method='PATCH', data={'status': 'published' if args.visible else 'draft'}, key=args.key, pk=args.section_id)
    return Outcome(data=after, resource=f'{args.kind}:{args.key}#{args.section_id}', changes=[Change(field='status', before=before, after=after['status'])],
                   recovery='Call it again with the opposite value.')


class Order(Host):
    section_ids: list[int] = Field(min_length=1, max_length=200, description='Every section id of the page, in the new order')


@capability('reorder_sections', scope='cms:publish', title='Reorder a page\'s sections', risk=WRITE)
def reorder_sections(ctx, args: Order):
    """Change the order of a page's sections on the LIVE website at once."""
    before = list(_sections(ctx, args))
    after = ctx.call(SECTION_VIEWS[args.kind][2], method='POST', data={'order': args.section_ids}, key=args.key)
    return Outcome(data={'order': [s['id'] for s in after]}, resource=f'{args.kind}:{args.key}', changes=[Change(field='order', before=before, after=args.section_ids)])


class NewSection(OnceArgs, Host):
    section_type: str = Field(max_length=40, pattern=r'^[a-z_]+$', description='From get_section_types')
    content: dict[str, Any] = Field(description='The fields of that section type')
    position: int | None = Field(None, ge=0, le=200, description='0 is the top. Left out: at the end')


@capability('add_section', scope='cms:write', title='Add a section (hidden)', risk=WRITE)
def add_section(ctx, args: NewSection):
    """Add a section to a CMS page or article. It stays HIDDEN from visitors until set_section_visibility shows it."""
    view = SectionAddView if args.kind == 'cms_page' else BlogSectionAddView
    with transaction.atomic():
        made = ctx.call(view, method='POST', key=args.key, data={'section_type': args.section_type, 'content': args.content, 'position': args.position})
        made = ctx.call(SECTION_VIEWS[args.kind][1], method='PATCH', data={'status': 'draft'}, key=args.key, pk=made['id'])
    return Outcome(data=made, resource=f'{args.kind}:{args.key}#{made["id"]}')


class SectionImage(Host):
    section_id: int = Field(ge=1)
    slot: str = Field(max_length=100, pattern=r'^[\w.\[\]-]+$', description='slot from the section\'s media list')
    image_id: int = Field(ge=1, description='From list_images')


@capability('set_section_image', scope='cms:publish', title='Set a section\'s image', risk=WRITE)
def set_section_image(ctx, args: SectionImage):
    """Put an uploaded image into one image slot of a section, LIVE at once if the section is visible."""
    slot = _section(ctx, args).media.filter(slot=args.slot).first()
    if slot is None:
        raise ToolError('invalid_input', 'This section has no such image slot. See media in get_page_sections.')
    before = slot.image_id
    view = SectionMediaUploadView if args.kind == 'cms_page' else BlogSectionMediaUploadView
    after = ctx.call(view, method='POST', data={'image_id': args.image_id}, key=args.key, pk=args.section_id, slot=args.slot)
    return Outcome(data=after, resource=f'{args.kind}:{args.key}#{args.section_id}', changes=[Change(field=args.slot, before=before, after=args.image_id)],
                   recovery=f'Set image_id {before} again.' if before else '')


# ---------------------------------------------------------------- collections

SLUG = r'^[a-z0-9]+(?:-[a-z0-9]+)*$'


class Collection(Args):
    collection: str = Field(pattern=r'^[-\w]+$', description='key from list_collections')


@capability('list_entries', scope='cms:read', title='List entries of a collection')
def list_entries(ctx, args: Collection):
    """The entries of one collection, newest first, including unpublished ones."""
    return ctx.call(CollectionEntriesView, key=args.collection)


class NewEntry(OnceArgs, Collection):
    title: str = Field(min_length=3, max_length=200)
    slug: str = Field('', max_length=200, pattern=r'^$|' + SLUG)


@capability('create_entry', scope='cms:write', title='Create an entry (unpublished)', risk=WRITE)
def create_entry(ctx, args: NewEntry):
    """Create a new, UNPUBLISHED entry (article, service, …) from the collection's template. Fill it with update_section_draft."""
    made = ctx.call(CollectionEntriesView, method='POST', data={'title': args.title, **({'slug': args.slug} if args.slug else {})}, key=args.collection)
    return Outcome(data=made, resource=f'{args.collection}:{args.title}'[:200])


class EntryStatus(Collection):
    slug: str = Field(max_length=200, pattern=SLUG)
    published: bool


@capability('set_entry_published', scope='cms:publish', title='Publish or unpublish an entry', risk=WRITE)
def set_entry_published(ctx, args: EntryStatus):
    """Put an entry on the live website or take it off. Refused while required images are missing."""
    after = ctx.call(CollectionEntryDetailView, method='PATCH', data={'status': 'published' if args.published else 'draft'}, key=args.collection, slug=args.slug)
    look = eyes.next_step(ctx, site_collections.entry_path(site_collections.all_collections()[args.collection], args.slug), words=str(after.get('title') or '')) if args.published else {}
    return Outcome(data={**after, **look}, resource=f'{args.collection}:{args.slug}', recovery='Call it again with the opposite value.')
