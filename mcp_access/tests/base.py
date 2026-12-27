"""Helpers any project can use to test its own capabilities:

    class OrderTools(McpTestCase):
        def test_x(self):
            result = self.run_tool('get_order', {'number': 'A1'})
"""
import hashlib
import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import transaction
from django.test import TestCase, override_settings
from django.utils import timezone
from oauth2_provider.models import get_access_token_model, get_application_model

from mcp_access import coverage, gateway, tokens
from mcp_access.conf import SCOPES
from mcp_access.models import McpApproval

SERVICE = 'test-service-token-' + 'x' * 32
PUBLIC = 'https://mcp.example.test/mcp'
ON = dict(MCP_ENABLED=True, MCP_SERVICE_TOKEN=SERVICE, MCP_PUBLIC_URL=PUBLIC, MCP_ISSUER_URL='https://testserver',
          MCP_APPROVER='', MCP_LOGIN_CHECK='')  # a project's own hooks are tested in the project


class McpTools:
    """The helpers without a base class, so that TransactionTestCase can use them too."""
    scopes = tuple(SCOPES)

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        log = logging.getLogger('mcp')  # expected refusals are not news; assertLogs still works
        log.propagate = False
        cls.addClassCleanup(setattr, log, 'propagate', True)

    def setUp(self):
        cache.clear()
        self.staff = self.make_user('mcp-staff', is_staff=True)
        self.app = get_application_model().objects.create(client_id='test-client', name='Test client', client_type='public',
                                                          authorization_grant_type='authorization-code', redirect_uris='https://client.example/cb')

    def make_user(self, name, **flags):
        User = get_user_model()
        fields = {f.name for f in User._meta.get_fields()}
        user = User(**{User.USERNAME_FIELD: name, **({'email': f'{name}@example.com'} if 'email' in fields else {}), **flags})
        user.set_password('pw-for-tests')
        user.save()
        return user

    def browse_as(self, user, client=None):
        """Sign a browser in as the project does it: some keep staff in a cookie of their own."""
        client = client or self.client
        client.force_login(user)
        for name in getattr(settings, 'MCP_TEST_STAFF_COOKIES', ()):
            client.cookies[name] = client.cookies[settings.SESSION_COOKIE_NAME].value

    def cms_url(self, path):
        """The CMS API may be mounted anywhere (/api/, /cms/api/)."""
        route = next(r for r, *_ in coverage.routes() if r.endswith('api/images/'))
        return '/' + route.removesuffix('images/') + path

    def make_token(self, user=None, scopes=None, resource=PUBLIC, minutes=10):
        raw = secrets.token_urlsafe(24)
        row = get_access_token_model().objects.create(
            user=user or self.staff, application=self.app, token=raw, token_checksum=hashlib.sha256(raw.encode()).hexdigest(),
            expires=timezone.now() + timedelta(minutes=minutes), scope=' '.join(self.scopes if scopes is None else scopes), resource=[resource] if resource else [])
        row.raw = raw
        return row

    def run_tool(self, tool, arguments=None, *, user=None, scopes=None, token=None):
        arguments = arguments or {}
        return gateway.invoke(tool, arguments, tokens.delegate(token or self.make_token(user, scopes), tool, arguments))

    def ok(self, tool, arguments=None, **kw):
        result = self.run_tool(tool, arguments, **kw)
        self.assertEqual(result['status'], 'completed', result)
        return result

    def refused(self, code, tool, arguments=None, **kw):
        result = self.run_tool(tool, arguments, **kw)
        self.assertEqual((result['status'], (result['error'] or {}).get('code')), ('error', code), result)
        return result

    def approve(self, result, by=None):
        """What the approval page does when a person clicks Approve."""
        self.assertEqual(result['status'], 'approval_required', result)
        self.browse_as(by or self.staff)
        return self.client.post(f'/mcp-admin/approvals/{result["approval"]["id"]}/', {'decision': 'approve'})

    def approved(self, tool, arguments, **kw):
        asked = self.run_tool(tool, arguments, **kw)
        self.approve(asked)
        return self.ok('apply_approved_action', {'approval_id': asked['approval']['id']}, **kw)

    def check_actions(self, actions, fill=None):
        """Hold every action against the real tool: what is called possible runs to the end, what is called closed is refused. Nothing stays.
        `fill`: {tool: the arguments a person would add}. For a closed action give all of them. Returns {tool: possible}."""
        for a in actions:
            ask = {**a.get('arguments', {}), **(fill or {}).get(a['tool'], {})}
            with self.subTest(a['tool'], possible=a['possible'], ask=ask), transaction.atomic():
                result = self.run_tool(a['tool'], ask)
                if a['possible']:
                    self.assertLessEqual({*a.get('needs', [])}, {*ask} | {'title', 'description'}, 'the test does not fill in what the action needs')
                    self.assertEqual(result['status'] == 'approval_required', a.get('approval', False), result)
                    if a.get('approval'):
                        self.approve(result)
                        result = self.run_tool('apply_approved_action', {'approval_id': result['approval']['id']})
                    self.assertEqual(result['status'], 'completed', result)
                else:
                    self.assertEqual(result['status'], 'error', result)
                    self.assertIn(result['error']['code'], ('conflict', 'not_found', 'invalid_input'), result)
                    self.assertNotIn('Check the input', result['error']['message'], 'refused for its arguments, not for its state')
                transaction.set_rollback(True)
        return {a['tool']: a['possible'] for a in actions}

    def pending(self, result):
        return McpApproval.objects.get(pk=result['approval']['id'])


@override_settings(**ON)
class McpTestCase(McpTools, TestCase):
    pass
