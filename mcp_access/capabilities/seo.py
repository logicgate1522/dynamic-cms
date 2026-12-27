"""Search settings, audits, internal links and redirects. These have no draft step in the CMS, so descriptions say LIVE."""
from pydantic import Field, model_validator

from api import product_facts
from api.link_views import LinkAuditView
from api.models import PageSEO, Redirect
from api.sitemaps import SitemapReportView
from api.views import (PageSEODetailView, PageSEOHistoryView, PageSEORevertView, RedirectViewSet, SEOAuditRollupView,
                       SEOAuditView, SEOResolveView)

from ..registry import SENSITIVE, WRITE, Args, capability
from ..results import Change, Outcome, Preview, ToolError
from .content import NO_PAGE, changes_between, page_seo_row

SITE_PATH = r'^/[^\s?#]*$'


class Page(Args):
    path: str = Field(max_length=255, pattern=r'^[^\s?#]*$', description='Page path from list_pages, e.g. /about. "/" is the home page.')


def _row(path):
    row = page_seo_row(path)
    if row is None:
        raise ToolError('not_found', NO_PAGE.format(path))
    return row


@capability('get_page_seo', scope='seo:read', title='Read a page\'s search settings')
def get_page_seo(ctx, args: Page):
    """What a page tells search engines: its saved SEO fields and the final title, description, canonical address and structured data."""
    row = _row(args.path)
    return {'path': row.path, 'saved': row.data, 'as_visitors_get_it': ctx.call(SEOResolveView, path=row.path)}


class ChangeSeo(Page):
    title: str | None = Field(None, min_length=5, max_length=120, description='Search title. Aim for at most 60 characters.')
    description: str | None = Field(None, min_length=20, max_length=320, description='Search description. Aim for 120 to 155 characters.')
    primary_keyword: str | None = Field(None, max_length=120)
    secondary_keywords: list[str] | None = Field(None, max_length=20)
    share_title: str | None = Field(None, max_length=120, description='Title when shared on social media')
    share_description: str | None = Field(None, max_length=320)

    @model_validator(mode='after')
    def something(self):
        if not (self.model_fields_set - {'path'}):
            raise ValueError('Give at least one field to change.')
        return self


@capability('update_page_seo', scope='seo:write', title='Change a page\'s search settings', risk=WRITE, many=5)
def update_page_seo(ctx, args: ChangeSeo):
    """Change a page's search title, description, keywords or share text. This is LIVE at once (there is no draft for SEO):
    show the user the new text first. Never invent claims, ratings or numbers. It cannot hide a page from search engines."""
    row, patch = _row(args.path), {}
    for field, key in (('title', 'seoTitle'), ('description', 'metaDescription')):
        if getattr(args, field) is not None:
            patch[key] = getattr(args, field)
    for field, group, key in (('primary_keyword', 'keywords', 'primary'), ('secondary_keywords', 'keywords', 'secondary'),
                              ('share_title', 'social', 'ogTitle'), ('share_description', 'social', 'ogDescription')):
        if getattr(args, field) is not None:
            patch.setdefault(group, {})[key] = getattr(args, field)
    before = row.data
    after = ctx.call(PageSEODetailView, method='PATCH', data=patch, path=row.path)
    entry = row.history.first()
    return Outcome(data={'path': row.path, 'saved': after}, resource=f'seo:{row.path}', changes=changes_between(before, after),
                   warnings=[w for w in (args.title and len(args.title) > 60 and 'The title is longer than 60 characters and may be cut off.',
                                         args.description and len(args.description) > 160 and 'The description is longer than 160 characters and may be cut off.') if w],
                   recovery=f'restore_page_seo with history_id {entry.pk} undoes this.' if entry else '')


@capability('get_page_seo_history', scope='seo:read', title='History of a page\'s search settings')
def get_page_seo_history(ctx, args: Page):
    """Earlier search settings of a page, newest first."""
    return ctx.call(PageSEOHistoryView, path=_row(args.path).path)


class RestoreSeo(Page):
    history_id: int = Field(ge=1, description='id from get_page_seo_history. Restores the values from BEFORE that change.')


@capability('restore_page_seo', scope='seo:write', title='Undo a search settings change', risk=WRITE)
def restore_page_seo(ctx, args: RestoreSeo):
    """Undo one change to a page's search settings, LIVE at once."""
    row = _row(args.path)
    before = row.data
    after = ctx.call(PageSEORevertView, method='POST', path=row.path, history_id=args.history_id)
    return Outcome(data={'path': row.path, 'saved': after}, resource=f'seo:{row.path}', changes=changes_between(before, after))


@capability('audit_page_seo', scope='seo:read', title='Audit a page')
def audit_page_seo(ctx, args: Page):
    """Check one page against the CMS's SEO rules: scores and what to fix, judged on what visitors and search engines get. It does not measure rankings or traffic."""
    return ctx.call(SEOAuditView, path=_row(args.path).path)


@capability('audit_site_seo', scope='seo:read', title='Audit the whole site')
def audit_site_seo(ctx, args: Args):
    """SEO score of every page, worst first, with what to fix on each. Pages hidden from search on purpose come last and need nothing.
    To solve them: take one page, use audit_page_seo, propose the new text, change it with update_page_seo, audit again.
    It does not measure rankings or traffic."""
    stale = product_facts.report()
    return Outcome(data=ctx.call(SEOAuditRollupView), warnings=[f'{len(stale)} texts name a price, discount or date the shop does not have: check_launch_readiness lists them.'] if stale else [])


@capability('get_internal_links', scope='seo:read', title='Internal link report')
def get_internal_links(ctx, args: Args):
    """The latest internal-link scan: orphaned or buried pages, weak link texts and suggested links."""
    return ctx.call(LinkAuditView)


@capability('get_sitemap_report', scope='seo:read', title='Sitemap report')
def get_sitemap_report(ctx, args: Args):
    """Every address the sitemap knows, whether it is included, and where it comes from."""
    return ctx.call(SitemapReportView)


class Find(Args):
    search: str = Field('', max_length=200)
    broken_only: bool = False


@capability('list_redirects', scope='seo:read', title='List redirects')
def list_redirects(ctx, args: Find):
    """Old addresses that forward to new ones. broken_only shows chains and redirects to pages hidden from search."""
    rows = ctx.call(RedirectViewSet.as_view({'get': 'list'}), query={'broken': '1' if args.broken_only else None, 'page_size': 100, 'search': args.search or None})
    items = rows['results'] if isinstance(rows, dict) else rows
    return {'redirects': [r for r in items if args.search.lower() in (r['source'] + ' ' + r['destination']).lower()],
            'more_exist': bool(isinstance(rows, dict) and rows.get('next'))}


class NewRedirect(Args):
    source: str = Field(max_length=500, pattern=SITE_PATH, description='Old path on this website, e.g. /old-page')
    destination: str = Field(max_length=500, pattern=SITE_PATH, description='New path on this website')
    permanent: bool = Field(True, description='True for a permanent move (301), false for a temporary one (302)')
    note: str = Field('', max_length=300)


def _redirect_preview(ctx, args):
    for value in (args.source, args.destination):
        if value.startswith('//') or '\\' in value:
            raise ToolError('invalid_input', 'Only paths on this website are allowed.')
    if args.source.rstrip('/') in ('', args.destination.rstrip('/')):
        raise ToolError('invalid_input', 'The home page cannot be redirected, and a redirect cannot point to itself.')
    existing = Redirect.objects.filter(source=args.source).values('id', 'destination', 'is_active').first()
    if existing:
        raise ToolError('conflict', f'{args.source} already forwards to {existing["destination"]}. Delete that redirect first.')
    live = PageSEO.objects.filter(path=args.source.strip('/')).exists()
    return Preview(summary=f'Forward everyone who opens {args.source} to {args.destination}.',
                   changes=[Change(field=args.source, before='opens normally' if live else None, after=f'forwards to {args.destination}')],
                   warnings=[f'{args.source} is a page the CMS knows. Visitors will no longer be able to open it.'] if live else [], state={'live': live})


@capability('create_redirect', scope='seo:write', title='Create a redirect', risk=SENSITIVE, preview=_redirect_preview)
def create_redirect(ctx, args: NewRedirect):
    """Forward an old address of this website to another page of this website."""
    made = ctx.call(RedirectViewSet.as_view({'post': 'create'}), method='POST', data={
        'source': args.source, 'destination': args.destination, 'permanent': args.permanent, 'status_code': 301 if args.permanent else 302, 'notes': args.note})
    return Outcome(data=made, resource=f'redirect:{made["id"]}', recovery=f'delete_redirect with redirect_id {made["id"]}.')


class OneRedirect(Args):
    redirect_id: int = Field(ge=1)


def _delete_preview(ctx, args):
    row = Redirect.objects.filter(pk=args.redirect_id).first()
    if row is None:
        raise ToolError('not_found', 'There is no such redirect.')
    return Preview(summary=f'Delete the redirect from {row.source} to {row.destination}.', changes=[Change(field=row.source, before=f'forwards to {row.destination}', after=None)],
                   warnings=['Old links to this address may show "not found".'], state={'source': row.source, 'destination': row.destination, 'updated': row.updated_at})


@capability('delete_redirect', scope='seo:write', title='Delete a redirect', risk=SENSITIVE, preview=_delete_preview)
def delete_redirect(ctx, args: OneRedirect):
    """Delete one redirect."""
    row = Redirect.objects.get(pk=args.redirect_id)
    gone = {'source': row.source, 'destination': row.destination}
    ctx.call(RedirectViewSet.as_view({'delete': 'destroy'}), method='DELETE', pk=args.redirect_id)
    return Outcome(data={'deleted': gone}, resource=f'redirect:{args.redirect_id}', recovery='create_redirect with the same addresses.')
