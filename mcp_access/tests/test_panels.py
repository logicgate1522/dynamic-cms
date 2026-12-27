"""Panels show and ask; they never decide, and nobody who did not switch them on gets one."""
import json
from dataclasses import replace

from django.test import override_settings
from pydantic import ValidationError

from mcp_access import panels, registry, tokens
from mcp_access.models import McpApproval

from .base import SERVICE, McpTestCase


class Panels(McpTestCase):
    def ask_service(self, tool, arguments):
        """The way a call comes from the MCP service: the only way that gets a view."""
        grant = tokens.delegate(self.make_token(self.staff), tool, arguments)
        return self.client.post(f'/api/mcp/v1/tools/{tool}/', json.dumps({'arguments': arguments, 'assertion': grant}), content_type='application/json',
                                HTTP_AUTHORIZATION=f'Bearer {SERVICE}', secure=True).json()

    def waiting(self):
        return McpApproval.objects.create(tool='x', arguments={}, state_hash='x', summary='Price: <b>1</b> to 2', user=self.staff, changes=[{'field': 'Price', 'before': 1, 'after': 2}],
                                          expires_at=self.later())

    def later(self):
        from datetime import timedelta

        from django.utils import timezone
        return timezone.now() + timedelta(minutes=5)

    def test_off_unless_switched_on(self):
        self.assertNotIn('view', self.ask_service('list_approval_requests', {}))
        self.assertFalse(any(c.manifest()['panel'] for c in registry.capabilities().values()))

    @override_settings(MCP_PANELS=True)
    def test_the_only_way_to_decide_is_the_page_of_this_server(self):
        row = self.waiting()
        for tool, arguments in (('list_approval_requests', {}), ('get_approval_request', {'approval_id': str(row.pk)})):
            answer = self.ask_service(tool, arguments)
            self.assertEqual(answer['status'], 'completed', answer)
            self.assertIn('Price: <b>1</b> to 2', json.dumps(answer['view']))
            links = [b for b in self.buttons(answer['view']) if b.get('open')]
            self.assertEqual([b['open'] for b in links], [f'https://testserver/mcp-admin/approvals/{row.pk}/'])
        row.refresh_from_db()
        self.assertEqual(row.status, 'pending')

    def buttons(self, view):
        found = list(view.get('buttons', []))
        for part in view['parts']:
            for r in part.get('rows', []):
                found += r.get('buttons', [])
        return found

    @override_settings(MCP_PANELS=True)
    def test_every_action_that_needs_a_person_comes_with_a_card(self):
        for cap in registry.capabilities().values():
            if cap.risk == 'sensitive':
                self.assertTrue(cap.manifest()['panel'], cap.name)
        view = panels.approval('New price', [{'field': 'Price', 'before': None, 'after': {'pictures': [1, 2]}}], ['Check it'], {'status': 'pending', 'url': 'https://testserver/x'}).model_dump(exclude_defaults=True)
        self.assertEqual(view['buttons'], [{'label': 'Look and decide', 'open': 'https://testserver/x'}])
        self.assertEqual(view['parts'][0]['rows'][0]['text'], '(empty) → 2 pictures (see them on the approval page)')

    def test_a_button_cannot_lead_elsewhere_or_change_something(self):
        for wrong in ({'open': 'https://evil.example/'}, {'open': 'https://testserver.evil.example/'}, {'open': 'javascript:alert(1)'}, {}, {'ask': 'a', 'show': 'b'}):
            with self.assertRaises(ValidationError):
                panels.Button(label='x', **wrong)

    @override_settings(MCP_PANELS=True)
    def test_a_panel_that_fails_never_spoils_the_answer(self):
        cap = registry.capabilities()['list_approval_requests']
        cap = replace(cap, panel=lambda data: 1 / 0)
        good = {'status': 'completed', 'data': []}
        with self.assertLogs('mcp', 'ERROR'):
            self.assertIsNone(panels.of(cap, good))
