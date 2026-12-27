"""Looking at pages, with a stand-in for the browser service. The service's own limits are tested in site_eyes/tests with a real browser."""
import base64
import io
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from django.core.checks import run_checks
from django.http import JsonResponse
from django.test import override_settings
from PIL import Image

from api.builtin_content import save_blocks
from api.models import ComponentData, ContentPage, DynamicSection

from .base import McpTestCase

TOKEN = 'eyes-' + 'y' * 40


def line(text, *blocks, y=10, **more):
    return {'text': text, 'kind': 'p', 'blocks': list(blocks), 'x': 0, 'y': y, 'width': 300, 'height': 20, 'size': 16, 'weight': '400', 'colour': '#111111', 'on': '#ffffff', 'font': 'Inter', **more}


def jpeg(size):
    out = io.BytesIO()
    Image.new('RGB', size, 'green').save(out, 'JPEG')
    return base64.b64encode(out.getvalue()).decode()


SEEN = {'path': '/about', 'device': 'phone', 'status': 200, 'title': 'About', 'description': 'D', 'finished_loading': True, 'width': 390, 'height': 3000, 'part': 0, 'parts': 4,
        'shows': {'y': 0, 'height': 3000}, 'notice_hidden': True, 'kept_in': {'sends_data': ['x/api/track']}, 'blocks': [{'name': 'about-hero', 'x': 0, 'y': 0, 'width': 390, 'height': 500}], 'more': False,
        'images': [{'address': 'https://x/a.png', 'alt': 'A', 'blocks': ['about-hero'], 'x': 0, 'y': 5, 'width': 10, 'height': 10, 'state': 'broken'}], 'wide': {'over': 0, 'by': []},
        'script_errors': [], 'failed_requests': [{'address': 'https://x/me', 'what': 'fetch', 'why': 'answered 401'}], 'pictures': {'shown': 1, 'not_shown': [], 'without_alt_text': [], 'on_other_hosts_not_checked': 0}, 'cut_off': [], 'h1': ['About'], 'language': 'en',
        'hidden_from_search': False, 'links': {'checked': 3, 'broken': [], 'not_checked': 1, 'to_other_websites_not_checked': 0, 'dead_anchors': []}, 'found': 'visible', 'times_looked': 1, 'seconds': 1.0}


class Eyes(McpTestCase):
    def setUp(self):
        super().setUp()
        case = self
        self.asked, self.reply = [], (200, {})

        class Browser(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                case.asked.append((self.path, self.headers['Authorization'], body))
                status, answer = case.reply
                data = json.dumps(answer if status != 200 else {**SEEN, **answer}).encode()
                self.send_response(status)
                self.end_headers()
                self.wfile.write(data)
        server = HTTPServer(('127.0.0.1', 0), Browser)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        on = override_settings(MCP_EYES_URL=f'http://127.0.0.1:{server.server_port}', MCP_EYES_TOKEN=TOKEN)
        on.enable()
        self.addCleanup(on.disable)
        save_blocks([{'name': 'about-hero', 'data': {'title': ['Every day', 'matters.'], 'lead': 'Built words'}}, {'name': 'footer', 'data': {'note': 'Made with care'}}], '/about')

    def test_a_picture_and_the_same_in_words(self):
        self.reply = 200, {'pictures': [jpeg((390, 2000)), jpeg((390, 1000))], 'text': [line('Every day matters.', 'about-hero', cut_off=True)]}
        seen = self.ok('view_page', {'path': '/about'})
        self.assertEqual(self.asked, [('/look', f'Bearer {TOKEN}', {'task': 'view', 'path': '/about', 'device': 'phone', 'block': '', 'part': 0})])
        size = Image.open(io.BytesIO(base64.b64decode(seen['image']['data']))).size
        self.assertEqual(max(size), 1568)
        self.assertAlmostEqual(size[0] / size[1], 804 / 2000, delta=.01)
        text = seen['data']['texts'][0]
        self.assertEqual((text['size'], text['colour'], text['behind_it'], text['font'], text['cut_off'], text['block']), (16, '#111111', '#ffffff', 'Inter', True, 'about-hero'))
        self.assertEqual(seen['data']['pictures'][0]['state'], 'broken')
        self.assertIn('1 pictures are not shown', ' '.join(seen['warnings']))
        self.assertIn('cookie notice', str(seen['warnings']))
        self.reply[1]['images'] = [{**SEEN['images'][0], 'state': 'not loaded'}]
        late = ' '.join(self.ok('view_page', {'path': '/about'})['warnings'])
        self.assertIn('1 pictures had not loaded yet', late)
        self.assertNotIn('are not shown', late)
        self.assertTrue(seen['untrusted_content'] and seen['picture'])

    def test_words_lead_to_their_block_and_field(self):
        page = ContentPage.objects.create(path='offers', title='Offers', status='published')
        section = DynamicSection.objects.create(host=page, section_type='rich_text', content={'heading': 'Our offers'}, draft_content={'heading': 'Not yet'})
        mark = f'section-{section.pk}'
        self.reply = 200, {'text': [line('EVERY DAY matters.', 'about-hero'), line('Made with care'), line('S$ 299'), line('Our offers', mark), line('Not yet', mark), line('x', 'section-999999')]}
        seen = self.ok('read_page', {'path': '/about'})['data']
        self.assertEqual([x['edit'] for x in seen['lines']], [
            [{'block': 'about-hero', 'fields': ['title.0', 'title.1']}], [{'block': 'footer', 'fields': ['note']}], [],
            [{'section_id': section.pk, 'kind': 'cms_page', 'key': 'offers', 'fields': ['heading']}], [], []])
        self.check_actions(seen['actions'], fill={'update_content_draft': {'changes': {'lead': 'x', 'note': 'x'}, 'allow_new_fields': True}, 'update_section_draft': {'changes': {'heading': 'x'}}})

    def test_a_draft_does_not_hide_what_visitors_see(self):
        ComponentData.objects.create(name='about-hero', data={'lead': 'Live words'}, draft_data={'lead': 'Draft words'})
        self.reply = 200, {'text': [line('Live words', 'about-hero'), line('Draft words', 'about-hero')]}
        self.assertEqual([bool(x['edit']) for x in self.ok('read_page', {'path': '/about'})['data']['lines']], [True, False])

    def test_faults(self):
        self.assertEqual(self.ok('check_page', {'path': '/about'})['data']['faults'], [])
        self.reply = 200, {'status': 404, 'h1': [], 'wide': {'over': 90, 'by': []}, 'links': {**SEEN['links'], 'broken': [{'path': '/x', 'why': 'answered 404'}]}}
        self.assertEqual(len(self.ok('check_page', {'path': '/about'})['data']['faults']), 4)

    @override_settings(PRODUCT_FACTS='api.tests_product_facts.facts')
    def test_a_price_or_date_the_shop_does_not_have(self):
        ComponentData.objects.create(name='about-faq', data={'answer': 'Delivery from 2 February 2027.'})        # folded away: visitors do not see it at first, search engines do
        ComponentData.objects.create(name='elsewhere', data={'answer': 'Only S$1.'})
        self.reply = 200, {'words': ['Now S$ 311.40', 'Now S$ 179'], 'shown_blocks': ['about-faq']}
        fault = next(f for f in self.ok('check_page', {'path': '/about'})['data']['faults'] if 'contradict' in f['fault'])
        self.assertEqual([r['text'] for r in fault['found']], ['Now S$ 311.40', 'Delivery from 2 February 2027.'])
        self.assertIn('2 texts', str(self.ok('audit_site_seo')['warnings']))
        draft = self.ok('update_content_draft', {'name': 'elsewhere', 'changes': {'answer': 'Now S$2, 40% off.'}})
        self.assertIn('S$2 (no price', str(draft['warnings']))
        self.assertNotIn('contradicts', str(self.ok('update_content_draft', {'name': 'elsewhere', 'changes': {'answer': 'Now S$179, 40% off.'}})['warnings']))

    def test_publishing_names_the_next_look(self):
        draft = self.ok('update_content_draft', {'name': 'about-hero', 'changes': {'lead': 'Fresh words'}})
        step = self.ok('publish_content', {'name': 'about-hero', 'draft_version': draft['data']['draft_version']})['data']['next']
        self.assertEqual((step['tool'], step['arguments']), ('wait_for_words', {'path': '/about', 'words': 'Fresh words'}))
        self.assertEqual(self.ok(step['tool'], step['arguments'])['data']['found'], 'visible')
        self.reply = 200, {'found': 'no', 'blocks': []}
        self.assertIn('call this again', str(self.ok(step['tool'], step['arguments'])['warnings']))
        draft = self.ok('update_content_draft', {'name': 'about-hero', 'changes': {'title': ['Every day', 'counts.']}})
        done = self.ok('publish_content', {'name': 'about-hero', 'draft_version': draft['data']['draft_version']})
        self.assertEqual(done['data']['next']['arguments']['words'], 'counts.', 'in a list only what is new')
        with override_settings(MCP_EYES_URL=''):
            draft = self.ok('update_content_draft', {'name': 'about-hero', 'changes': {'lead': 'Other words'}})
            self.assertNotIn('next', self.ok('publish_content', {'name': 'about-hero', 'draft_version': draft['data']['draft_version']})['data'])

    def test_a_section_page_too(self):
        page = ContentPage.objects.create(path='offers', title='Offers', status='published')
        section = DynamicSection.objects.create(host=page, section_type='rich_text', content={'heading': 'Our offers'})
        draft = self.ok('update_section_draft', {'kind': 'cms_page', 'key': 'offers', 'section_id': section.pk, 'changes': {'heading': 'Better offers'}})
        done = self.ok('publish_page_drafts', {'kind': 'cms_page', 'key': 'offers', 'draft_version': draft['data']['draft_version']})
        self.assertEqual(done['data']['next']['arguments'], {'path': '/offers', 'words': 'Better offers'})

    def test_refusals_are_told_plainly(self):
        for error, code in (('busy', 'rate_limited'), ('closed', 'permission_denied'), ('bad_path', 'invalid_input'), ('leads_away', 'conflict'), ('too_slow', 'external_service_unavailable')):
            self.reply = 400, {'error': error, 'message': 'Because.'}
            self.assertEqual(self.refused(code, 'view_page', {'path': '/x'})['error']['message'], 'Because.')
        with override_settings(MCP_EYES_URL='http://127.0.0.1:9'):
            self.refused('external_service_unavailable', 'view_page', {'path': '/x'})
        with override_settings(MCP_EYES_URL=''):
            self.assertIn('not set up', self.refused('external_service_unavailable', 'check_page', {'path': '/x'})['error']['message'])
        self.refused('invalid_input', 'view_page', {'path': '/x', 'url': 'http://x'})
        self.refused('invalid_input', 'view_page', {'path': '/x', 'block': 'a"]'})
        self.refused('permission_denied', 'view_page', {'path': '/x'}, scopes=['seo:read'])

    def test_the_browser_has_a_credential_of_its_own(self):
        with override_settings(MCP_EYES_TOKEN='short'):
            self.assertIn('mcp.E004', [e.id for e in run_checks()])
        self.assertNotIn('mcp.E004', [e.id for e in run_checks()])

    def previewed(self, *shown, **after):
        state = {'block': 'about-hero', 'picture': jpeg((780, 900)), 'parts': 1, 'text': [line('Old words', 'about-hero')], 'wide': {'over': 0, 'by': []}, 'height': 3000, 'pictures_not_shown': []}
        self.reply = 200, {'shown': list(shown), 'before': state, 'after': {**state, 'text': [line('New words', 'about-hero')], **after}}

    def test_a_draft_beside_the_page_as_it_is(self):
        self.refused('conflict', 'preview_draft', {'path': '/about'})
        self.assertEqual(self.asked, [], 'without a draft no page is opened')
        saved = self.ok('update_content_draft', {'name': 'about-hero', 'changes': {'lead': 'New words'}})['data']
        self.ok('update_content_draft', {'name': 'footer', 'changes': {'note': 'Other'}})
        self.previewed('blocks/about-hero', wide={'over': 40, 'by': []}, text=[line('New words', 'about-hero', cut_off=True)])
        seen = self.ok('preview_draft', {'path': '/about', 'device': 'tablet'})
        sent = self.asked[-1][2]
        self.assertEqual((sent['task'], sent['device'], sorted(sent['drafts']['blocks'])), ('preview', 'tablet', ['about-hero', 'footer']))
        self.assertEqual(sent['drafts']['blocks']['about-hero']['lead'], 'New words')
        data = seen['data']
        self.assertEqual((data['drafts_on_this_page'], data['texts_now'], data['texts_with_the_draft'][0]['text'], len(data['faults'])), (['about-hero'], ['Old words'], 'New words', 2))
        size = Image.open(io.BytesIO(base64.b64decode(seen['image']['data']))).size
        self.assertAlmostEqual(size[0] / size[1], (780 * 2 + 24) / 900, delta=.02)
        self.assertEqual(data['actions'], [{'tool': 'publish_content', 'possible': True, 'arguments': {'name': 'about-hero', 'draft_version': saved['draft_version']}}])
        self.check_actions(data['actions'])
        self.assertEqual(ComponentData.objects.get(name='about-hero').data, {}, 'looking publishes nothing')

    def test_a_page_that_did_not_take_the_draft_is_said_so(self):
        self.ok('update_content_draft', {'name': 'footer', 'changes': {'note': 'Other'}})
        self.previewed()
        self.assertIn('could not see it', str(self.refused('conflict', 'preview_draft', {'path': '/about'})))
        self.refused('conflict', 'preview_draft', {'path': '/about', 'block': 'about-hero'})
        self.previewed('blocks/footer', picture=None, block=None)
        self.assertIn('hidden', str(self.ok('preview_draft', {'path': '/about', 'block': 'footer'})['warnings']))

    def test_the_draft_of_a_section(self):
        page = ContentPage.objects.create(path='guide', title='Guide', status='published')
        one, two, off = (DynamicSection.objects.create(host=page, section_type='rich_text', order=n, content={'title': f'T{n}', 'content': ['x']}, status=s) for n, s in enumerate(('published', 'published', 'draft')))
        self.ok('update_section_draft', {'kind': 'cms_page', 'key': 'guide', 'section_id': two.pk, 'changes': {'title': 'Better'}})
        self.previewed('pages/content:guide', block=f'section-{two.pk}')
        seen = self.ok('preview_draft', {'path': '/guide'})['data']
        drafts = self.asked[-1][2]['drafts']
        self.assertEqual(drafts['sections'], [f'section-{two.pk}'])
        self.assertEqual([s['content']['title'] for s in drafts['pages']['content:guide']], ['T0', 'Better'], 'a section that is not published stays away')
        self.assertNotIn('draft_content', str(drafts))
        self.assertEqual((seen['drafts_on_this_page'], [a['tool'] for a in seen['actions']]), ([f'section-{two.pk}'], ['publish_page_drafts']))
        self.check_actions(seen['actions'])

    def test_a_headline_in_pieces_is_shown_as_one(self):
        whole = 'Every day matters. Always'
        self.reply = 200, {'text': [line('Every day', 'about-hero', headline=0, whole=whole), line('matters. Always', 'about-hero', y=40, headline=0, whole=whole), line('Built words', 'about-hero')]}
        page = self.ok('read_page', {'path': '/about'})['data']
        headline = {'visitors_read': whole, 'fields': ['title.0', 'title.1'], 'words_fixed_in_the_design': 'Always'}
        self.assertEqual(page['headlines'], [{'block': 'about-hero', **headline}])
        self.assertEqual(page['lines'][1]['edit'], [{'block': 'about-hero', 'fields': ['title.1'], 'words_fixed_in_the_design': 'Always'}])
        self.assertEqual(self.ok('get_content', {'name': 'about-hero'})['data']['headlines'], [headline])
        looked = len(self.asked)
        self.ok('get_content', {'name': 'about-hero'})
        self.assertEqual(len(self.asked), looked, 'one look for one text')
        said = self.ok('update_content_draft', {'name': 'about-hero', 'changes': {'title': ['Every night', 'matters.']}})['warnings']
        self.assertIn('"Always", which are part of the design', str(said))
        self.assertFalse(self.ok('update_content_draft', {'name': 'about-hero', 'changes': {'lead': 'x y z'}}).get('warnings') and 'lead' in str(said))
        self.reply = 503, {'error': 'busy', 'message': 'Busy'}
        self.assertEqual(self.ok('get_content', {'name': 'footer'})['data']['headlines'], [], 'reading works while the browser does not')

    def test_addresses_in_answers_are_the_public_ones(self):
        from mcp_access.context import Context
        for issuer in ('https://api.example.com', 'http://localhost:8000', 'https://api.example.com:8443'):
            with override_settings(MCP_ISSUER_URL=issuer, ALLOWED_HOSTS=['*']):
                self.assertEqual(Context(self.staff).call(lambda request: JsonResponse({'at': request.build_absolute_uri('/x.png')})), {'at': issuer + '/x.png'})
