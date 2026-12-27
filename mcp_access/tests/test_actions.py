"""What the tools say is possible, held against what they really accept."""
from django.core.cache import cache

from api.builtin_content import save_blocks
from api.models import BlogPost, ComponentData, ContentPage, DynamicSection, PageSEO, SiteSettings, UploadedImage
from mcp_access import registry
from mcp_access.actions import Action, possible
from mcp_access.context import Context
from mcp_access.models import McpControl

from .base import McpTestCase


class Counts(McpTestCase):
    def test_the_overview_counts_what_the_site_really_has(self):
        save_blocks([{'name': n, 'label': n, 'data': {'heading': n}} for n in ('hero', 'faq', 'footer', 'untouched')], '/')
        ComponentData.objects.create(name='hero', data={'heading': 'Other words'})
        ComponentData.objects.create(name='faq', data={}, draft_data={'heading': 'Soon'}, status='draft')
        ComponentData.objects.create(name='footer', data={'heading': 'footer'})   # changed once and put back
        ComponentData.objects.create(name='seeded', data={'a': 1})                # saved by the project, unknown to the design
        for path in ('home', 'about', 'services/a', 'blog/news'):
            PageSEO.objects.create(path=path, data={'seoTitle': f'Title of {path}'})
        ContentPage.objects.create(path='services/a', title='A')
        BlogPost.objects.create(slug='news', title='News')
        info = self.ok('get_site_info')['data']
        self.assertEqual({k: info[k] for k in ('content_blocks', 'content_blocks_edited', 'content_blocks_with_draft', 'designed_pages', 'cms_pages', 'articles')},
                         {'content_blocks': 5, 'content_blocks_edited': 3, 'content_blocks_with_draft': 1, 'designed_pages': 2, 'cms_pages': 1, 'articles': 1})
        blocks = self.ok('list_content')['data']
        self.assertEqual((blocks['count'], [b['name'] for b in blocks['blocks'] if b['edited']]), (5, ['faq', 'hero', 'seeded']))
        pages = {p['path']: p for p in self.ok('list_pages')['data']['pages']}
        self.assertEqual((sorted(pages), pages['/']['title']), (['/', '/about', '/blog/news', '/services/a'], 'Title of home'))
        self.assertTrue(self.ok('list_content', {'page': '/'})['data']['count'])  # the address list_pages gives is the one list_content knows


class Possible(McpTestCase):
    def setUp(self):
        super().setUp()
        cache.clear()

    def test_a_text_block(self):
        save_blocks([{'name': 'hero', 'label': 'Hero', 'data': {'heading': 'As designed'}}], '/about')
        fill = {'update_content_draft': {'name': 'hero', 'changes': {'heading': 'Newer'}}, 'publish_content': {'name': 'hero', 'draft_version': '0' * 64},
                'restore_content_revision': {'name': 'hero', 'revision_id': 1}}

        def now():
            answers = self.ok('get_content', {'name': 'hero'})['data']['actions']
            fill['publish_content'] = next((a['arguments'] for a in answers if a['tool'] == 'publish_content' and a['possible']), fill['publish_content'])
            return self.check_actions(answers, fill)
        self.assertEqual(now(), {'update_content_draft': True, 'publish_content': False, 'restore_content_revision': False})
        self.ok('update_content_draft', {'name': 'hero', 'changes': {'heading': 'New'}})
        fill['restore_content_revision']['revision_id'] = self.ok('get_content_history', {'name': 'hero'})['data'][-1]['id']
        self.assertEqual(now(), {'update_content_draft': True, 'publish_content': True, 'restore_content_revision': True, 'discard_drafts': True})
        self.ok('publish_content', fill['publish_content'])
        fill['restore_content_revision']['revision_id'] = self.ok('get_content_history', {'name': 'hero'})['data'][-1]['id']
        self.assertEqual(now(), {'update_content_draft': True, 'publish_content': False, 'restore_content_revision': True})

    def test_a_designed_page_and_one_made_of_sections(self):
        save_blocks([{'name': 'hero', 'label': 'Hero', 'data': {'heading': 'As designed'}}], '/about')
        PageSEO.objects.create(path='about', data={'seoTitle': 'About'})
        ContentPage.objects.create(path='services/a', title='A', status='published')
        BlogPost.objects.create(slug='news', title='News')
        fill = {'update_content_draft': {'name': 'hero', 'changes': {'heading': 'New'}}, 'update_page_seo': {'title': 'A longer title'},
                'add_section': {'kind': 'cms_page', 'key': 'about', 'section_type': 'banner', 'content': {'text': 'Hi'}, 'idempotency_key': 'section-1'}}
        ask = lambda page: self.ok('list_content', {'page': page})['data']['actions']  # noqa: E731
        self.assertEqual(self.check_actions(ask('/about/'), fill), {'update_content_draft': True, 'update_page_seo': True, 'add_section': False})
        for page in ('/services/a', '/blog/news'):
            fill |= {'update_page_seo': {'path': page, 'title': 'A longer title'}, 'update_content_draft': {'name': 'nothing', 'changes': {'a': 1}}}
            self.assertEqual(self.check_actions(ask(page), fill), {'update_content_draft': False, 'update_page_seo': False, 'get_page_sections': True})

    def test_a_page_made_of_sections(self):
        page = ContentPage.objects.create(path='services/a', title='A')
        SiteSettings.objects.create(pk=1, data={'collections': {'services': {'label': 'Service', 'hostKind': 'content', 'indexPath': 'services', 'pathPrefix': 'services', 'sections': ['text']}}})
        host, entry = {'kind': 'cms_page', 'key': 'services/a'}, {'collection': 'services', 'slug': 'a', 'published': True}
        image = UploadedImage.objects.create(category='x', alt_text='A')
        fill = {'update_section_draft': {**host, 'section_id': 1, 'changes': {'heading': 'New'}}, 'publish_page_drafts': {**host, 'draft_version': '0' * 64},
                'set_section_visibility': {**host, 'section_id': 1, 'visible': False}, 'reorder_sections': {**host, 'section_ids': [1]},
                'set_section_image': {**host, 'section_id': 1, 'slot': 'image', 'image_id': image.pk},
                'add_section': {**host, 'section_type': 'banner', 'content': {'text': 'Hi'}, 'idempotency_key': 'section-1'}, 'set_entry_published': entry}

        def now():
            return self.check_actions(self.ok('get_page_sections', host)['data']['actions'], fill)
        closed = dict.fromkeys(('update_section_draft', 'publish_page_drafts', 'set_section_visibility', 'reorder_sections', 'set_section_image'), False)
        self.assertEqual(now(), {**closed, 'add_section': True, 'set_entry_published': True})
        one, two = (DynamicSection.objects.create(host=page, section_type='text', order=n, content={'heading': 'H', 'content': 'x'}, status='published') for n in (0, 1))
        two.media.create(slot='image', required=True)
        for tool in ('update_section_draft', 'set_section_visibility'):
            fill[tool]['section_id'] = one.pk
        fill['set_section_image']['section_id'], fill['reorder_sections']['section_ids'] = two.pk, [two.pk, one.pk]
        self.assertEqual(now(), {**dict.fromkeys(closed, True), 'publish_page_drafts': False, 'add_section': True, 'set_entry_published': False})  # its picture is missing
        self.ok('update_section_draft', {**host, 'section_id': one.pk, 'changes': {'heading': 'New'}})
        fill['publish_page_drafts'] = {}
        two.media.update(image=image)
        self.assertTrue(all(now().values()))

    def test_what_the_connection_may_not_use_is_closed(self):
        ctx = Context(self.staff)
        ctx.scopes = {'cms:read', 'cms:write'}
        McpControl.objects.update_or_create(pk=1, defaults={'enabled': True, 'disabled_tools': ['update_content_draft']})
        draft, publish = possible(ctx, Action(tool='update_content_draft', arguments={'name': 'a'}), Action(tool='publish_content', arguments={'name': 'a'}))
        self.assertEqual((draft['possible'], draft['why_not']), (False, 'Switched off by staff.'))
        self.assertIn('cms:publish', publish['why_not'])
        self.assertNotIn('arguments', publish)

    def test_an_action_cannot_name_what_does_not_exist(self):
        ctx = Context(self.staff)
        for wrong in (Action(tool='no_such_tool'), Action(tool='publish_content', arguments={'nam': 'a'}), Action(tool='publish_content', needs=['reason'])):
            with self.assertRaises(registry.RegistryError):
                possible(ctx, wrong)
