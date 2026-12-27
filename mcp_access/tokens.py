"""The two trust boundaries.

1. A client's OAuth token: checked here on every use, so a revoked token or a removed staff member stops at once.
2. The delegation: Django's own 60-second, single-use signature over (person, tool, exact arguments). The MCP
   service can ask for one only by presenting a valid user token, and cannot create one itself.
"""
import hashlib
import hmac
import json
import uuid
from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings
from django.core import signing
from django.utils import timezone
from oauth2_provider.models import get_access_token_model, get_refresh_token_model

from .conf import is_our_resource
from .models import McpControl
from .results import ToolError

SALT = 'mcp_access.delegation.v1'
DELEGATION_SECONDS = 60


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), default=str).encode()).hexdigest()


def is_service(request):
    """Is the caller our own MCP container? (Bearer MCP_SERVICE_TOKEN)"""
    expected = settings.MCP_SERVICE_TOKEN
    given = request.META.get('HTTP_AUTHORIZATION', '')
    return len(expected) >= 32 and hmac.compare_digest(given.encode(), f'Bearer {expected}'.encode())


def is_on():
    return bool(settings.MCP_ENABLED) and McpControl.load().enabled


def _usable(token):
    """An unexpired token of an active staff member, issued for THIS MCP address."""
    return token is not None and not token.is_expired() and _staff_and_ours(token)


def _staff_and_ours(token):
    if token.user is None:
        return False
    if not (token.user.is_active and token.user.is_staff):
        return False
    # No audience means "good anywhere" to the OAuth library. Here it means refused.
    resources = token.resource or []
    return bool(resources) and all(is_our_resource(r) for r in resources)


def _tokens():
    return get_access_token_model().objects.select_related('user', 'application')


def find_token(raw):
    if not isinstance(raw, str) or not raw or not is_on():
        return None
    token = _tokens().filter(token_checksum=hashlib.sha256(raw.encode()).hexdigest()).first()
    return token if _usable(token) else None


def token_scopes(token):
    return set(token.scope.split()) & set(settings.MCP_SCOPES)


def client_name(token):
    return (token.application.name or token.application.client_id)[:200] if token.application else ''


@dataclass(frozen=True)
class Caller:
    """Who a call is made for. `token` is the access token it rests on right now."""
    user: object
    client_name: str
    scopes: frozenset
    token: object


def caller(token):
    return Caller(token.user, client_name(token), frozenset(token_scopes(token)), token)


# ---- a long job outlives the 15 minutes of an access token, but never the connection that started it

def connection(token):
    """What identifies this connection from one access token to the next: {'family'} when the app may renew it, else {'token_id'}."""
    renewal = get_refresh_token_model().objects.filter(access_token_id=token.pk, revoked__isnull=True).first()
    return {'family': renewal.token_family, 'token_id': None} if renewal and renewal.token_family else {'family': None, 'token_id': token.pk}


def still_connected(user_id, family, token_id, scopes):
    """The Caller if that connection could be used right now, else None. The same conditions as for a normal call, except that the
    access token itself may have run out while the app is idle and could renew it. Never more than `scopes`."""
    if not is_on():
        return None
    if family:
        idle = timezone.now() - timedelta(seconds=settings.OAUTH2_PROVIDER['REFRESH_TOKEN_EXPIRE_SECONDS'])
        renewal = get_refresh_token_model().objects.select_related('access_token__user', 'access_token__application').filter(
            user_id=user_id, token_family=family, revoked__isnull=True, access_token__expires__gt=idle).order_by('-pk').first()
        token = renewal.access_token if renewal else None
        good = token is not None and _staff_and_ours(token)
    else:
        token = _tokens().filter(pk=token_id, user_id=user_id).first()
        good = _usable(token)
    if not good:
        return None
    return Caller(token.user, client_name(token), frozenset(token_scopes(token) & set(scopes)), token)


def delegate(token, tool, arguments):
    return signing.dumps({'jti': str(uuid.uuid4()), 'tok': token.pk, 'sub': token.user_id, 'tool': tool,
                          'args': digest(arguments), 'aud': settings.MCP_ISSUER_URL}, salt=SALT)


def accept_delegation(assertion, tool, arguments):
    """(request id, token) or ToolError. The caller still has to spend the request id."""
    refused = ToolError('authentication_required', 'This request is not authorised. Reconnect and try again.')
    try:
        claims = signing.loads(assertion, salt=SALT, max_age=DELEGATION_SECONDS)
    except (signing.BadSignature, TypeError, AttributeError):
        raise refused from None
    if claims['aud'] != settings.MCP_ISSUER_URL or claims['tool'] != tool or claims['args'] != digest(arguments):
        raise refused
    token = _tokens().filter(pk=claims['tok'], user_id=claims['sub']).first()
    if not is_on() or not _usable(token):
        raise refused
    return claims['jti'], token


def revoke_user(user):
    """End every AI connection of one person. Their website sign-in is untouched."""
    from oauth2_provider.models import get_grant_model, get_refresh_token_model
    get_refresh_token_model().objects.filter(user=user, revoked__isnull=True).update(revoked=timezone.now())
    get_grant_model().objects.filter(user=user).delete()
    return get_access_token_model().objects.filter(user=user).delete()[0]
