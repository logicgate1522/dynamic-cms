"""How chat apps introduce themselves: each publishes a client document, and we use what it and we both support.

The library takes a document only if it names one single sign-in method and grant. Real apps list everything they can
do and expect the server to choose from its own published metadata, so the choice is made here. Whatever is chosen
stays a public client: PKCE is required, and codes go only to the return addresses in the app's own document.
"""
from oauth2_provider.cimd import SafeMetadataFetcher
from oauth2_provider.settings import oauth2_settings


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
