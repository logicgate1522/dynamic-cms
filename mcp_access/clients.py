"""How chat apps introduce themselves: each publishes a client document, and we use what it and we both support.

The library takes a document only if it names one single sign-in method and grant. Real apps list everything they can
do and expect the server to choose from its own published metadata, so the choice is made here. Whatever is chosen
stays a public client: PKCE is required, and codes go only to the return addresses in the app's own document.
"""
from oauth2_provider.cimd import CIMDError, SafeMetadataFetcher, _build_application_kwargs
from oauth2_provider.settings import oauth2_settings

# The documents the apps people really use publish today. `manage.py mcp apps` asks them again: they can change at any time.
APPS = {'ChatGPT': 'https://chatgpt.com/oauth/client.json', 'Claude': 'https://claude.ai/oauth/mcp-oauth-client-metadata',
        'Claude Code': 'https://claude.ai/oauth/claude-code-client-metadata'}


def why_refused(url):
    """'' when the document published at this address right now is accepted at sign-in, else the reason."""
    try:
        document, _ = ClientDocuments().fetch(url)
        if document.get('client_id') != url:
            return 'the document names another client_id'
        _build_application_kwargs(document)
    except CIMDError as exc:
        return str(exc)
    return ''


def in_common(document):
    """The app's document, reduced to what this server offers. With nothing in common it stays as it is and is refused."""
    document = dict(document)
    methods = document.get('token_endpoint_auth_methods_supported')
    if isinstance(methods, list) and 'none' in methods:
        document['token_endpoint_auth_method'] = 'none'
    grants = document.get('grant_types')
    if isinstance(grants, list) and 'authorization_code' in grants:
        document['grant_types'] = [g for g in grants if g in oauth2_settings.OAUTH2_GRANT_TYPES_SUPPORTED]
    return document


class ClientDocuments(SafeMetadataFetcher):
    def fetch(self, client_id):
        document, max_age = super().fetch(client_id)
        return in_common(document), max_age
