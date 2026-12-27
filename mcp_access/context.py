"""Runs an existing API view as the signed-in person, so its own validation and role checks decide."""
import json
import logging

from django.core.exceptions import PermissionDenied
from django.core.serializers.json import DjangoJSONEncoder
from django.http import Http404
from django.test.client import RequestFactory
from django.conf import settings
from urllib.parse import urlsplit

from .results import ToolError

log = logging.getLogger('mcp')
CODES = {400: 'invalid_input', 401: 'permission_denied', 403: 'permission_denied', 404: 'not_found', 405: 'invalid_input',
         409: 'conflict', 413: 'invalid_input', 415: 'invalid_input', 422: 'invalid_input', 429: 'rate_limited',
         502: 'external_service_unavailable', 503: 'external_service_unavailable', 504: 'external_service_unavailable'}


def plain(value):
    """JSON types only: dates, decimals and model values become what the API would send."""
    return json.loads(json.dumps(value, cls=DjangoJSONEncoder))


def _message(body):
    if isinstance(body, dict):
        for key in ('error', 'detail', 'message'):
            if isinstance(body.get(key), str):
                return body[key]
    return 'The request was refused. See fields for the reason.' if body else 'The request was refused.'


class Context:
    """`user`: the staff member. `locking`: true while an approved action runs, inside a transaction."""

    def __init__(self, user, *, client_name='', locking=False):
        self.user, self.client_name, self.locking = user, client_name, locking
        self.scopes = set()  # the gateway sets what this connection was given
        self.caller = None   # and who it is (tokens.Caller)

    def call(self, view, *, method='GET', query=None, data=None, files=None, **kwargs):
        """Call a view FUNCTION (or class) directly. No URL is built from tool input, so input cannot reach another route."""
        view = view.as_view() if hasattr(view, 'as_view') else view
        # The view builds addresses of pictures from its request: they must be the public ones, with https and port.
        at = urlsplit(settings.MCP_ISSUER_URL)
        factory = RequestFactory(SERVER_NAME=at.hostname or 'localhost', HTTP_ACCEPT='application/json')
        public = {'secure': at.scheme == 'https', 'SERVER_PORT': str(at.port or (443 if at.scheme == 'https' else 80))}
        query = {k: v for k, v in (query or {}).items() if v is not None}
        if files:
            request = factory.generic(method, '/', query_params=query, **public) if method == 'GET' else factory.post('/', {**(data or {}), **files}, query_params=query, **public)
        else:
            body = b'' if method == 'GET' else json.dumps(data or {}, cls=DjangoJSONEncoder).encode()
            request = factory.generic(method, '/', body, content_type='application/json', query_params=query, **public)
        request.user = request._force_auth_user = self.user  # the second is how DRF accepts an already authenticated user
        request._dont_enforce_csrf_checks = True
        request.mcp_client = self.client_name
        try:
            response = view(request, **kwargs)
            if hasattr(response, 'render') and not getattr(response, 'is_rendered', True):
                response.render()
        except Http404 as exc:
            raise ToolError('not_found', 'Not found.') from exc
        except PermissionDenied as exc:
            raise ToolError('permission_denied', 'You do not have permission to do this.') from exc
        raw = b''.join(response.streaming_content) if getattr(response, 'streaming', False) else response.content
        try:
            body = json.loads(raw) if raw else None
        except ValueError:
            body = raw.decode('utf-8', 'replace')
        if response.status_code >= 400:
            code = CODES.get(response.status_code, 'internal_error')
            if code == 'internal_error':
                log.error('mcp view failed status=%s view=%s', response.status_code, getattr(view, '__name__', view))
                raise ToolError(code, 'The application could not complete this. Nothing more is known; check the current state before retrying.')
            raise ToolError(code, _message(body), body if isinstance(body, dict) else None)
        return body
