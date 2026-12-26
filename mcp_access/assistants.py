"""The chat apps people connect, for the "Ask ChatGPT / Claude" buttons: which one this person has connected and how to open a chat."""
from urllib.parse import urlsplit

from django.conf import settings
from django.urls import reverse
from oauth2_provider.models import get_refresh_token_model

from . import tokens

# `link` + the encoded text opens a new chat with the text filled in.
ASSISTANTS = (
    {'id': 'chatgpt', 'name': 'ChatGPT', 'hosts': ('chatgpt.com', 'openai.com'), 'link': 'https://chatgpt.com/?q='},
    {'id': 'claude', 'name': 'Claude', 'hosts': ('claude.ai', 'claude.com'), 'link': 'https://claude.ai/new?q='},
)


def _hosts(application):
    """Where the app really lives: its published id and its return addresses. The name it gives itself proves nothing."""
    return {(urlsplit(u).hostname or '').lower() for u in [application.client_id, *application.redirect_uris.split()] if u.startswith('https://')}


def for_user(user):
    hosts = set()
    if tokens.is_on():
        for row in get_refresh_token_model().objects.filter(user=user, revoked__isnull=True).select_related('application'):
            hosts |= _hosts(row.application)
    return {
        'enabled': tokens.is_on(), 'project': settings.MCP_PROJECT, 'connect_url': settings.MCP_ISSUER_URL + reverse('mcp-connections'),
        'assistants': [{'id': a['id'], 'name': a['name'], 'link': a['link'],
                        'connected': any(h == ours or h.endswith('.' + ours) for h in hosts for ours in a['hosts'])} for a in ASSISTANTS],
    }
