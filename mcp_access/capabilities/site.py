"""What this website is and what it contains."""
from pydantic import Field

from django.conf import settings

from api import site_collections
from api.models import BlogPost, ComponentData, ContentPage, PageSEO, SiteSettings
from api.collection_views import CollectionListView

from ..conf import FRAMEWORK_VERSION
from ..registry import Args, capability


@capability('get_site_info', scope='cms:read', title='About this website')
def get_site_info(ctx, args: Args):
    """What this website is, its languages and business name, how much content it has, and what you may do here. Start here."""
    row = SiteSettings.objects.filter(pk=1).first()
    data = (row.data if row else {}) or {}
    seo = data.get('seoDefaults') or {}
    return {
        'project': settings.MCP_PROJECT, 'framework_version': FRAMEWORK_VERSION, 'signed_in_as': ctx.user.get_username(),
        'permissions': sorted(ctx.scopes), 'site_url': seo.get('siteUrl') or getattr(settings, 'FRONTEND_URL', ''),
        'business': data.get('siteName') or (data.get('organization') or {}).get('name') or '',
        'content_blocks': ComponentData.objects.count(), 'cms_pages': ContentPage.objects.count(), 'blog_posts': BlogPost.objects.count(),
        'how_changes_work': 'Content changes are saved as drafts. Visitors see them only after publish_content.',
    }


class Pages(Args):
    search: str = Field('', max_length=120, description='Part of a path or title')


@capability('list_pages', scope='cms:read', title='List website pages')
def list_pages(ctx, args: Pages):
    """Every page the CMS knows: designed pages (fixed layout, editable text), pages built in the CMS, and articles.
    Layouts of designed pages cannot be changed here; that is developer work."""
    rows = {}
    for p in PageSEO.objects.order_by('path'):
        rows['/' + p.path.strip('/')] = {'kind': 'designed', 'title': (p.data or {}).get('title') or (p.data or {}).get('metaTitle') or '', 'status': 'live'}
    for p in ContentPage.objects.order_by('path'):
        rows['/' + p.path.strip('/')] = {'kind': 'cms_page', 'title': p.title, 'status': p.status, 'sections_key': p.path}
    for b in BlogPost.objects.order_by('slug'):
        rows[f'/blog/{b.slug}'] = {'kind': 'article', 'title': b.title, 'status': b.status, 'sections_key': b.slug}
    needle = args.search.lower()
    pages = [{'path': k, **v} for k, v in rows.items() if needle in k.lower() or needle in v['title'].lower()]
    return {'count': len(pages), 'pages': pages[:300], 'more': max(0, len(pages) - 300)}


@capability('list_collections', scope='cms:read', title='List collections')
def list_collections(ctx, args: Args):
    """The kinds of page that can be created here (articles, services, …) with their settings and entry counts."""
    return ctx.call(CollectionListView)
