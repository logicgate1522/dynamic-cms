"""What this website is and what it contains."""
from pydantic import Field

from django.conf import settings

from api import site_collections
from api.models import BlogPost, ContentPage, PageSEO, SiteSettings
from api.collection_views import CollectionListView

from ..conf import FRAMEWORK_VERSION
from ..registry import Args, capability
from .content import all_blocks


def _pages():
    """{path: page}: every page the CMS knows. One list for the overview and for list_pages, so they never disagree."""
    rows = {}
    for p in PageSEO.objects.order_by('path'):
        path = p.path.strip('/')
        rows['/' if path == 'home' else '/' + path] = {'kind': 'designed', 'title': (p.data or {}).get('seoTitle') or '', 'status': 'live'}
    for p in ContentPage.objects.order_by('path'):
        rows['/' + p.path.strip('/')] = {'kind': 'cms_page', 'title': p.title, 'status': p.status, 'sections_key': p.path}
    for b in BlogPost.objects.order_by('slug'):
        rows[f'/blog/{b.slug}'] = {'kind': 'article', 'title': b.title, 'status': b.status, 'sections_key': b.slug}
    return rows


@capability('get_site_info', scope='cms:read', title='About this website')
def get_site_info(ctx, args: Args):
    """What this website is, its languages and business name, how much content it has, and what you may do here. Start here."""
    row = SiteSettings.objects.filter(pk=1).first()
    data = (row.data if row else {}) or {}
    seo = data.get('seoDefaults') or {}
    blocks, kinds = all_blocks(), [p['kind'] for p in _pages().values()]
    return {
        'project': settings.MCP_PROJECT, 'framework_version': FRAMEWORK_VERSION, 'signed_in_as': ctx.user.get_username(),
        'permissions': sorted(ctx.scopes), 'site_url': seo.get('siteUrl') or getattr(settings, 'FRONTEND_URL', ''),
        'business': data.get('siteName') or (data.get('organization') or {}).get('name') or '',
        'content_blocks': len(blocks), 'content_blocks_edited': sum(b['edited'] for b in blocks), 'content_blocks_with_draft': sum(b['has_draft'] for b in blocks),
        'designed_pages': kinds.count('designed'), 'cms_pages': kinds.count('cms_page'), 'articles': kinds.count('article'),
        'how_changes_work': 'Content changes are saved as drafts. Visitors see them only after publish_content.',
    }


class Pages(Args):
    search: str = Field('', max_length=120, description='Part of a path or title')


@capability('list_pages', scope='cms:read', title='List website pages')
def list_pages(ctx, args: Pages):
    """Every page the CMS knows: designed pages (fixed layout, editable text), pages built in the CMS, and articles.
    Layouts of designed pages cannot be changed here; that is developer work. What can be done with one page: list_content with `page`
    for a designed page, get_page_sections for the others."""
    needle = args.search.lower()
    pages = [{'path': k, **v} for k, v in _pages().items() if needle in k.lower() or needle in v['title'].lower()]
    return {'count': len(pages), 'pages': pages[:300], 'more': max(0, len(pages) - 300)}


@capability('list_collections', scope='cms:read', title='List collections')
def list_collections(ctx, args: Args):
    """The kinds of page that can be created here (articles, services, …) with their settings and entry counts."""
    return ctx.call(CollectionListView)
