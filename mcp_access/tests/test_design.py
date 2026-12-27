"""Colours, fonts and spacing: only what the project lists, only as a draft, never harder to read."""
import json
import tempfile
from pathlib import Path

from django.test import override_settings
from django.urls import reverse

from api import look
from api.builtin_content import save_blocks
from api.models import ComponentData

from .base import McpTestCase

SPEC = {'colours': {'ink': {'label': 'Ink', 'css': ['--ink'], 'default': '#101010', 'used_for': 'Text', 'readable_on': [['paper', 4.5]]},
                    'accent': {'label': 'Accent', 'css': ['--accent'], 'default': '#C9A05B', 'used_for': 'Lines', 'readable_on': [['paper', 4.5]]},
                    'paper': {'label': 'Paper', 'css': [], 'default': '#FFFFFF'}},
        'fonts': {'headings': {'label': 'Headings', 'css': ['--h'], 'default': 'Plain', 'choices': {'Plain': 'var(--a)', 'Book': 'var(--b)'}}}}


class TheLook(McpTestCase):
    def setUp(self):
        super().setUp()
        with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f:
            json.dump(SPEC, f)
        self.addCleanup(Path(f.name).unlink)
        on = override_settings(SITE_LOOK=f.name)
        on.enable()
        self.addCleanup(on.disable)
        save_blocks([{'name': 'hero', 'data': {'title': 'Hello'}, 'label': 'Hero'}], '/')

    def test_from_a_draft_to_the_site_and_back(self):
        first = self.ok('get_design')['data']
        self.assertEqual((first['colours']['ink']['now'], first['colours']['paper']['changeable'], first['draft_version']), ('#101010', False, None))
        made = self.ok('change_design', {'colours': {'ink': '#00102e'}, 'fonts': {'headings': 'Book'}, 'blocks': [{'block': 'hero', 'headline': 'larger', 'screens': 'wide'}, {'block': 'hero', 'space': 'roomy'}]})
        self.assertEqual({c['field']: (c['before'], c['after']) for c in made['changes']}['colours.ink'], ('#101010', '#00102E'))
        self.assertEqual(ComponentData.objects.get(name='site-look').data, {}, 'only a draft')
        self.check_actions(self.ok('get_design')['data']['actions'], {'change_design': {'colours': {'ink': '#000000'}}, 'restore_content_revision': {'revision_id': getattr(ComponentData.objects.get(name='site-look').revisions.first(), 'pk', 1)}})
        self.ok('publish_content', {'name': 'site-look', 'draft_version': made['data']['draft_version']})
        now = self.ok('get_design')['data']
        self.assertEqual((now['colours']['ink']['now'], now['fonts']['headings']['now']), ('#00102E', 'Book'))
        self.assertEqual(now['blocks'], {'hero': {'phone': {'space': 'roomy'}, 'wide': {'headline': 'larger', 'space': 'roomy'}}})
        back = next(h for h in self.ok('get_content_history', {'name': 'site-look'})['data'] if h['data'].get('colours', {}).get('ink') == '#101010')
        self.ok('restore_content_revision', {'name': 'site-look', 'revision_id': back['id']})
        after = self.ok('get_design')['data']
        self.assertEqual((after['colours']['ink']['now'], after['blocks']), ('#101010', {}))

    def test_nothing_else_gets_in(self):
        for ask, word in (({'colours': {'ink': 'red;}body{display:none'}}, 'like #1A2B3C'), ({'colours': {'nope': '#000000'}}, 'Allowed'), ({'colours': {'paper': '#000000'}}, 'fixed'),
                          ({'fonts': {'headings': 'url(x)'}}, 'Plain, Book'), ({'blocks': [{'block': 'nowhere', 'space': 'tight'}]}, 'No block'), ({'colours': {'ink': '#EEEEEE'}}, 'too hard to read')):
            with self.subTest(ask=ask):
                self.assertIn(word, str(self.refused('invalid_input', 'change_design', ask)))
        for ask in ({}, {'blocks': [{'block': 'hero'}]}, {'blocks': [{'block': 'hero', 'space': '9rem'}]}, {'blocks': [{'block': 'a b', 'space': 'tight'}]}):
            self.refused('invalid_input', 'change_design', ask)
        # The other ways to the same block keep the same rules.
        self.refused('invalid_input', 'update_content_draft', {'name': 'site-look', 'changes': {'colours': {'ink': 'x'}}})
        self.browse_as(self.staff)
        for method in ('patch', 'put'):
            for body in ({'colours': {'ink': '</style><script>'}}, {'script': 'x'}, {'blocks': {'a"]{}': {'phone': {'space': 'tight'}}}}, {'blocks': []}):
                r = getattr(self.client, method)(reverse('home-component', kwargs={'name': 'site-look'}), json.dumps(body), content_type='application/json')
                self.assertEqual(r.status_code, 400, (method, body))
        self.assertFalse(ComponentData.objects.filter(name='site-look').exists())

    def test_what_is_weak_already_may_stay_or_get_better(self):
        self.assertLess(look.contrast('#C9A05B', '#FFFFFF'), 4.5)
        self.ok('change_design', {'colours': {'ink': '#000000'}})
        self.ok('change_design', {'colours': {'accent': '#B08A4A'}})
        self.refused('invalid_input', 'change_design', {'colours': {'accent': '#D9B97C'}})
        self.assertEqual((look.contrast('#000000', '#FFFFFF'), look.contrast('#777777', '#777777')), (21.0, 1.0))

    @override_settings(SITE_LOOK='')
    def test_a_site_without_a_list_says_so(self):
        self.assertIn('not set up', str(self.refused('external_service_unavailable', 'get_design')))
        self.refused('external_service_unavailable', 'change_design', {'colours': {'ink': '#000000'}})
