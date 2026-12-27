"""Looking at the website's own pages as a visitor who has agreed to nothing: pictures, words, faults. It cannot click, fill in or send anything."""
import base64
import io
from typing import Literal

from PIL import Image
from pydantic import Field

from api import look, product_facts
from api.models import ComponentData, DynamicSection
from api.section_views import _get_host

from .. import eyes, files
from ..actions import Action, possible
from ..registry import Args, capability
from ..results import Outcome, ToolError
from ..tokens import digest
from .content import SECTION_VIEWS, _address, _drafts_version, all_blocks, fields_inside, find_in, headlines, index_words

SIDE = 1568     # what the models look at without shrinking it again
KEPT_IN = {'sends_data': 'Requests that send data, such as counting visits', 'other_host': 'Requests to other websites', 'leaves_the_page': 'Attempts to open another page'}


class Page(Args):
    path: str = Field(min_length=1, max_length=500, description='Path on this website, for example / or /about. No question mark')


class Shown(Page):
    device: Literal['phone', 'tablet', 'desktop'] = 'phone'


def sheet(pictures):
    """The strips of a long page side by side, left to right, as one picture."""
    strips = [Image.open(io.BytesIO(base64.b64decode(p))).convert('RGB') for p in pictures]
    if len(strips) == 1:
        return base64.b64decode(pictures[0])
    out = Image.new('RGB', (sum(s.width for s in strips) + 24 * (len(strips) - 1), max(s.height for s in strips)), '#8a8a8a')
    x = 0
    for s in strips:
        out.paste(s, (x, 0))
        x += s.width + 24
    data = io.BytesIO()
    out.save(data, 'JPEG', quality=90)
    return data.getvalue()


def _kept_in(found):
    return {KEPT_IN[k]: v for k, v in found.items() if k in KEPT_IN}


def _line(t):
    """One line of text with how it looks."""
    return {'text': t['text'][:300], 'block': next(iter(t['blocks']), None), 'kind': t['kind'], 'top': t['y'], 'left': t['x'], 'width': t['width'], 'height': t['height'], 'font': t['font'],
            'size': t['size'], 'weight': t['weight'], 'colour': t['colour'], 'behind_it': t['on'], **{k: True for k in ('cut_off', 'beyond_screen') if t.get(k)}}


class View(Shown):
    block: str = Field('', max_length=255, pattern=r'^[-\w]*$', description='Only this block, by its name from list_content or the blocks of an earlier answer')
    part: int = Field(0, ge=0, le=60, description='0: the whole page small, as an overview. 1, 2, …: that part in readable size, from the top')


@capability('view_page', scope='cms:read', title='Look at a page', untrusted=True, picture=True)
def view_page(ctx, args: View):
    """A screenshot of one page of this website as visitors see it, on a phone, tablet or desktop, and the same in words: the texts with their
    position, size, font and colours, the blocks, the pictures, what is cut off or wider than the screen. Start with the whole page, then look at
    `part` 1, 2, … or at one `block` for details."""
    seen = eyes.look('view', args.path, device=args.device, block=args.block, part=args.part)
    parts, part = seen['parts'], seen['part']
    faults = [i for i in seen['images'] if i['state'] != 'ok']
    data = {**{k: seen[k] for k in ('path', 'device', 'status', 'title', 'width', 'height', 'part', 'parts', 'shows')}, 'redirected': seen.get('redirected', []),
            'layout_of_the_picture': 'The page in strips, read each strip from top to bottom, then the next one to the right.' if len(seen['pictures']) > 1 else 'One piece of the page.',
            'blocks': seen['blocks'], 'texts': [_line(t) for t in seen['text']],
            'pictures': [{'address': i['address'], 'alt': i['alt'], 'block': next(iter(i['blocks']), None), 'top': i['y'], 'left': i['x'], 'width': i['width'], 'height': i['height'], 'state': i['state']} for i in seen['images']],
            'wider_than_the_screen_by': seen['wide']['over'], 'what_is_too_wide': seen['wide']['by'], 'not_loaded_on_purpose': _kept_in(seen['kept_in'])}
    notes = []
    if seen['status'] and seen['status'] >= 400:
        notes.append(f'The page answered {seen["status"]}: visitors do not see a normal page here.')
    if not seen['finished_loading']:
        notes.append('The page had not finished loading when the picture was taken.')
    if seen['notice_hidden']:
        notes.append('The cookie notice that a new visitor sees was left out of the picture.')
    if faults:
        late = sum(i['state'] == 'not loaded' for i in faults)
        if late:
            notes.append(f'{late} pictures had not loaded yet when this was taken. That is no fault of the page: look once more before you judge.')
        if len(faults) > late:
            notes.append(f'{len(faults) - late} pictures are not shown on this part: see `state`.')
    if not part and parts > 1:
        notes.append(f'Small print cannot be read here. Use part 1 to {parts}, or a block.')
    return Outcome(data=data, warnings=notes, image=files.for_the_model(sheet(seen['pictures']), SIDE))


def _places(ctx, path):
    """Where words of this page can live: {marker in the page: (what to say about it, index of its published words)}, and the blocks known to be on it."""
    places, here = {}, []
    for b in all_blocks():
        places[b['name']] = ({'block': b['name']}, index_words(b['published']))
        if path in b['pages'] or path.rstrip('/') in [p.rstrip('/') for p in b['pages']]:
            here.append(b['name'])
    return places, here


def _section(marker):
    """The section of a page built in the CMS, from its mark in the page."""
    number = marker.removeprefix('section-')
    if marker == number or not number.isdigit() or len(number) > 9:
        return None
    row = DynamicSection.objects.filter(pk=int(number)).first()
    if row is None or row.host is None:
        return None
    article = hasattr(row.host, 'slug')
    return {'section_id': row.pk, 'kind': 'article' if article else 'cms_page', 'key': row.host.slug if article else row.host.path}, index_words(row.content)


def _add(places, name):
    if section := _section(name):
        places[name] = section
    return section


def _where(text, marks, places, here):
    """The fields a line of text comes from: first the blocks it stands in, then the other blocks of the page."""
    for name in marks:
        if name not in places:
            _add(places, name)
        if name in places and (fields := find_in(places[name][1], text)):
            return [{**places[name][0], 'fields': fields}]
    for name in marks:          # the line holds more than its fields: some words are written into the design
        if name in places:
            fields, fixed = fields_inside(places[name][1], text)
            if fields:
                return [{**places[name][0], 'fields': fields, 'words_fixed_in_the_design': fixed}]
    if len(text) < 4:
        return []
    return [{**places[n][0], 'fields': f} for n in here if n not in marks and (f := find_in(places[n][1], text))][:3]


class Read(Shown):
    block: str = Field('', max_length=255, pattern=r'^[-\w]*$', description='Only this block')


@capability('read_page', scope='cms:read', title='Read a page as visitors see it', untrusted=True)
def read_page(ctx, args: Read):
    """The visible words of one page, in order, each with the block and field it comes from, ready for get_content and update_content_draft
    (or get_page_sections and update_section_draft for a section). `edit` is empty for words that are no text of the CMS: product names,
    prices, menus made in code. `headlines` lists every headline as one, with all the fields it is made of: change them together.
    Compares with what is published, not with drafts."""
    seen = eyes.look('read', args.path, device=args.device, block=args.block)
    places, here = _places(ctx, seen['path'])
    lines, blocks = [], {}
    whole = [{**places[n][0], **h} for n in dict.fromkeys(n for t in seen['text'] for n in t['blocks']) if n in places or _add(places, n) for h in headlines(seen['text'], n, places[n][1])]
    for t in seen['text']:
        found = _where(t['text'], t['blocks'], places, here)
        lines.append({'text': t['text'], 'kind': t['kind'], 'in_block': next(iter(t['blocks']), None), 'edit': found})
        for f in found:
            if 'block' in f:
                blocks[f['block']] = Action(tool='update_content_draft', arguments={'name': f['block']}, needs=['changes'])
            else:
                blocks[f'section-{f["section_id"]}'] = Action(tool='update_section_draft', arguments={k: f[k] for k in ('kind', 'key', 'section_id')}, needs=['changes'])
    notes = [] if seen['finished_loading'] else ['The page had not finished loading.']
    if seen['status'] and seen['status'] >= 400:
        notes.append(f'The page answered {seen["status"]}: this is an error page.')
    return Outcome(data={**{k: seen[k] for k in ('path', 'device', 'status', 'title', 'description')}, 'redirected': seen.get('redirected', []), 'lines': lines, 'headlines': whole, 'more': seen['more'],
                         'editable_lines': sum(bool(x['edit']) for x in lines), 'actions': possible(ctx, *blocks.values())}, warnings=notes)


@capability('check_page', scope='cms:read', title='Check a page for faults', untrusted=True)
def check_page(ctx, args: Shown):
    """Opens one page and lists what is wrong with it for visitors: script errors, requests that fail, links of this website that lead nowhere,
    pictures that do not load or have no description, text that is cut off, content wider than the screen, prices and dates that contradict the shop. It judges nothing about design."""
    seen = eyes.look('check', args.path, device=args.device)
    wide, links, pictures = seen['wide'], seen['links'], seen['pictures']
    faults = []

    def fault(what, rows):
        if rows:
            faults.append({'fault': what, 'found': rows})
    if seen['status'] and seen['status'] >= 400:
        fault(f'The page answers {seen["status"]} instead of a normal page', [{'path': seen['path']}])
    if not seen['finished_loading']:
        fault('The page does not finish loading in time', [{'path': seen['path']}])
    fault('Errors in the page\'s own scripts', seen['script_errors'])
    signed_out = [r for r in seen['failed_requests'] if r['why'] == 'answered 401']   # a page asking "who is signed in?" gets this for every visitor
    fault('Requests that fail', [r for r in seen['failed_requests'] if r not in signed_out])
    fault('Pictures that are not shown', pictures['not_shown'])
    fault('Links that lead nowhere', links['broken'])
    fault('Links to a place on this page that does not exist', links['dead_anchors'])
    fault(f'Content is {wide["over"]} pixels wider than the screen', wide['by'] or ([{'by': wide['over']}] if wide['over'] else []))
    fault('Text that is cut off', seen['cut_off'])
    fault('Pictures without a description (alt text)', pictures['without_alt_text'])
    facts = product_facts.current()
    if facts:       # what a visitor reads, and what the blocks of this page hold folded away or for search engines only
        read = [{'text': t[:300], 'wrong': wrong} for t in dict.fromkeys(seen.get('words', [])) if (wrong := product_facts.contradictions(t, facts))]
        here = tuple(f'block “{b}”' for b in seen.get('shown_blocks', []))
        fault('Prices, discounts or dates that contradict the shop', read + [r for r in product_facts.report() if here and r['where'].startswith(here)])
    if len(seen['h1']) != 1:
        faults.append({'fault': f'The page has {len(seen["h1"])} main headings (h1) instead of one', 'found': seen['h1']})
    if not seen['title']:
        faults.append({'fault': 'The page has no title', 'found': []})
    return {**{k: seen[k] for k in ('path', 'device', 'status', 'title', 'description', 'h1', 'height', 'hidden_from_search')}, 'redirected': seen.get('redirected', []), 'faults': faults,
            'checked': {'pictures': pictures['shown'], 'links': links['checked']},
            'normal_for_a_visitor_who_is_not_signed_in': sorted({r['address'] for r in signed_out}),
            'not_checked': {'links': links['not_checked'], 'links_to_other_websites': links['to_other_websites_not_checked'], 'pictures_on_other_hosts': pictures['on_other_hosts_not_checked'],
                            'not_loaded_on_purpose': _kept_in(seen['kept_in']), 'note': 'Forms, buttons and signing in are never tried.'}}


class Draft(Shown):
    block: str = Field('', max_length=255, pattern=r'^[-\w]*$', description='Only this place: a block name, or section-<number>. Empty: all drafts of the page, the picture shows the first. A draft of the site-wide look is always shown too')
    part: int = Field(1, ge=1, le=60, description='A tall block comes in parts, from the top')


def _drafts(ctx, path, only):
    """(what the page needs to show the drafts, how to publish each of them). Read from the CMS; the website itself never gets them."""
    rows = ComponentData.objects.filter(status='draft').exclude(draft_data={})
    blocks = {c.name: c.draft_data for c in (rows.filter(name__in=[only, look.NAME]) if only else rows)}     # a changed look shows in every block
    publish = {n: Action(tool='publish_content', arguments={'name': n, 'draft_version': digest(d)}) for n, d in blocks.items()}
    pages, marks, clean = {}, [], path.strip('/')
    for kind, host_kind, key in (('cms_page', 'content', clean), ('article', 'blog', clean.rsplit('/', 1)[-1])):
        host = _get_host(host_kind, key) if key and _address(kind, key) == '/' + clean else None
        if host is None:
            continue
        out = ctx.call(SECTION_VIEWS[kind][0], key=key)
        out = out if isinstance(out, list) else out.get('results', [])
        sections = [s for s in out if s['status'] == 'published']
        waiting = [s for s in sections if s.get('draft_content') is not None and only in ('', f'section-{s["id"]}')]
        if waiting:
            ids = {s['id'] for s in waiting}
            pages[f'{host_kind}:{key}'] = [{**{k: v for k, v in s.items() if k != 'draft_content'}, 'content': s['draft_content'] if s['id'] in ids else s['content']} for s in sections]
            marks += [f'section-{i}' for i in sorted(ids)]
            version = _drafts_version([r for r in DynamicSection.objects.filter(pk__in=[s['id'] for s in out]) if r.draft_content is not None])
            publish.update({m: Action(tool='publish_page_drafts', arguments={'kind': kind, 'key': key, 'draft_version': version}) for m in marks})
    return {'blocks': blocks, 'pages': pages, 'sections': marks}, publish


@capability('preview_draft', scope='cms:read', title='See a draft on the page', untrusted=True, picture=True)
def preview_draft(ctx, args: Draft):
    """How a page will look with its drafts, beside how it looks now: before on the left, after on the right. Nothing is published and visitors cannot
    see it. Do this after changing text, once each on `phone`, `tablet` and `desktop`, show the user what changes, and publish only after their yes."""
    drafts, publish = _drafts(ctx, args.path, args.block)
    if not publish:
        raise ToolError('conflict', 'There is no such draft. list_drafts shows what is waiting; change something first with update_content_draft or update_section_draft.')
    seen = eyes.look('preview', args.path, device=args.device, block=args.block, part=args.part, drafts=drafts)
    before, after = seen['before'], seen['after']
    here = [n.split('/', 1)[1] for n in seen['shown'] if n.startswith('blocks/')]
    if any(n.startswith('pages/') for n in seen['shown']):
        here += drafts['sections']
    here = sorted(set(here))
    if not here:
        raise ToolError('conflict', 'This page did not take the draft: the block is not on this page, or this part of the website cannot show drafts. list_content names the pages of a block. '
                                    'Tell the user that you could not see it before publishing; they can look at it on the website while signed in.')
    faults = []
    if after['wide']['over'] > before['wide']['over']:
        faults.append({'fault': f'With the draft the page is {after["wide"]["over"]} pixels wider than the screen', 'found': after['wide']['by']})
    was_cut = {t['text'] for t in before['text'] if t.get('cut_off') or t.get('beyond_screen')}
    if cut := [t['text'][:200] for t in after['text'] if (t.get('cut_off') or t.get('beyond_screen')) and t['text'] not in was_cut]:
        faults.append({'fault': 'Text that is cut off with the draft', 'found': cut})
    if gone := [i for i in after.get('pictures_not_shown', []) if i['state'] == 'broken']:
        faults.append({'fault': 'Pictures that are not shown with the draft', 'found': [i['address'] for i in gone]})
    pictures = [p for p in (before['picture'], after['picture']) if p]
    notes = ['Other sizes to look at: ' + ', '.join(d for d in ('phone', 'tablet', 'desktop') if d != args.device) + '.']
    if not after['picture']:
        notes.append('With the draft this block is hidden: visitors would no longer see it. The picture shows it as it is now.')
    elif not before['picture']:
        notes.append('Visitors do not see this block now. The picture shows it with the draft.')
    actions = list({(a.tool, str(a.arguments)): a for n in here if (a := publish.get(n))}.values())
    data = {**{k: seen[k] for k in ('path', 'device', 'status')}, 'picture_shows': after['block'] or before['block'], 'part': args.part, 'parts': max(before.get('parts', 1), after.get('parts', 1)),
            'layout_of_the_picture': 'Left: now. Right: with the draft.' if len(pictures) == 2 else 'One picture.',
            'drafts_on_this_page': here, 'texts_now': [t['text'][:300] for t in before['text']], 'texts_with_the_draft': [_line(t) for t in after['text']],
            'faults': faults, 'actions': possible(ctx, *actions)}
    return Outcome(data=data, warnings=notes, image=files.for_the_model(sheet(pictures), SIDE) if pictures else None)


class Words(Page):
    words: str = Field(min_length=2, max_length=300, description='A piece of the new text, exactly as it should stand on the page')


@capability('wait_for_words', scope='cms:read', title='Wait until words are on a page', untrusted=True)
def wait_for_words(ctx, args: Words):
    """Opens the real page again and again, for up to about 15 seconds, until the given words are there. Use it after publishing, then tell the user what
    visitors see. `found`: visible, hidden (on the page but folded away), or no."""
    seen = eyes.look('words', args.path, words=args.words)
    found = seen['found']
    notes = {'no': ['Not there yet. Pages refresh within about a minute: call this again, at most three times. If the words stay away, say so and do not publish again.'],
             'hidden': ['The words are in the page but not visible at once, for example inside a closed question or menu.']}.get(found, [])
    return Outcome(data={**{k: seen[k] for k in ('path', 'status', 'found', 'times_looked', 'seconds')}, 'redirected': seen.get('redirected', []), 'in_block': next(iter(seen['blocks']), None)}, warnings=notes)
