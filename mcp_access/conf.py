"""MCP configuration. A project's settings.py calls `configure(globals(), ...)` once; everything else reads here."""
import os
from urllib.parse import urlsplit

from django.conf import settings

FRAMEWORK_VERSION = '1.0.0'

# Scopes every dynamic-cms project has. A project adds its own with configure(extra_scopes=...).
SCOPES = {
    'cms:read': 'Read pages, content, drafts and revision history',
    'cms:write': 'Prepare content changes as drafts (visitors do not see them)',
    'cms:publish': 'Publish drafts and restore earlier versions on the live website',
    'seo:read': 'Read SEO settings and run audits',
    'seo:write': 'Change SEO titles, descriptions and redirects on the live website',
    'media:read': 'See uploaded images and where they are used',
    'media:manage': 'Upload images and edit their details',
    'forms:read': 'Read form submissions, which include personal details',
    'forms:manage': 'Mark form submissions as read or spam',
    'tracking:read': 'Read the tracking plan and its health',
    'analytics:read': 'See traffic, funnels, page-to-page journeys and single visits (no personal details)',
    'analytics:manage': 'Create and change the funnels shown in Journeys',
    'settings:read': 'Read site settings and launch readiness',
    'settings:manage': 'Change the business name, contact details and other site settings',
}

# Hosts whose published client document (CIMD) may ask staff for access.
DEFAULT_CLIENT_HOSTS = ['claude.ai', 'claude.com', 'chatgpt.com', 'openai.com']
# Where chat apps keep the files of a conversation. A picture is fetched from these hosts only. A leading dot means any subdomain: only for a
# domain that belongs to the app as a whole. OpenAI publishes no list; the second host is what ChatGPT really sent (27 December 2026, a user in
# South Asia). It lies on storage that anybody can rent, where a name like it is free to register: exact names only, never a pattern.
DEFAULT_FILE_HOSTS = ['.oaiusercontent.com', 'oaisdmntprindiasocentral.blob.core.windows.net']
UNIVERSAL_CAPABILITIES = ['mcp_access.capabilities.site', 'mcp_access.capabilities.content',
                          'mcp_access.capabilities.seo', 'mcp_access.capabilities.media',
                          'mcp_access.capabilities.operations', 'mcp_access.capabilities.approvals',
                          'mcp_access.capabilities.eyes', 'mcp_access.capabilities.jobs',
                          'mcp_access.capabilities.design', 'mcp_access.capabilities.brand',
                          'mcp_access.capabilities.journeys']


def _list(name, default):
    raw = os.environ.get(name, '')
    return [x.strip() for x in raw.split(',') if x.strip()] or list(default)


def configure(g, *, project, capability_modules=(), extra_scopes=None, approver='', login_check='', staff_cookies=()):
    """Add the MCP settings to a settings module's globals. MCP stays off until MCP_ENABLED=1."""
    g['INSTALLED_APPS'] = [*g['INSTALLED_APPS'], 'oauth2_provider', 'mcp_access']
    issuer = os.environ.get('MCP_ISSUER_URL', 'http://localhost:8000').rstrip('/')
    g.update(
        MCP_ENABLED=os.environ.get('MCP_ENABLED', '0') == '1',
        MCP_PROJECT=project,
        MCP_ISSUER_URL=issuer,
        MCP_PUBLIC_URL=os.environ.get('MCP_PUBLIC_URL', 'http://localhost:8100/mcp').rstrip('/'),
        MCP_SERVICE_TOKEN=os.environ.get('MCP_SERVICE_TOKEN', ''),
        MCP_CAPABILITY_MODULES=[*UNIVERSAL_CAPABILITIES, *capability_modules],
        MCP_SCOPES={**SCOPES, **(extra_scopes or {})},
        MCP_APPROVER=approver,
        MCP_LOGIN_CHECK=login_check,
        MCP_TEST_STAFF_COOKIES=staff_cookies,  # extra cookies that hold the staff session, for the tests only
        MCP_FILE_HOSTS=[h.lower() for h in [*DEFAULT_FILE_HOSTS, *_list('MCP_FILE_HOSTS', [])]],  # the environment adds hosts
        # The browser that looks at the website's own pages (site_eyes/). Empty: the tools say that it is not set up.
        MCP_EYES_URL=os.environ.get('MCP_EYES_URL', '').rstrip('/'),
        MCP_EYES_TOKEN=os.environ.get('MCP_EYES_TOKEN', ''),
        # Answers as small pages inside chat apps that can show them (panels.py). Off: every app gets text, as before.
        MCP_PANELS=os.environ.get('MCP_PANELS', '0') == '1',
        MCP_CALLS_PER_MINUTE=int(os.environ.get('MCP_CALLS_PER_MINUTE', '120')),
        MCP_WRITES_PER_MINUTE=int(os.environ.get('MCP_WRITES_PER_MINUTE', '30')),
        MCP_APPROVAL_MINUTES=int(os.environ.get('MCP_APPROVAL_MINUTES', '30')),
    )
    g['OAUTH2_PROVIDER'] = {
        # offline_access gives no permission; ChatGPT looks for it before it keeps a connection alive.
        'SCOPES': {**g['MCP_SCOPES'], 'offline_access': 'Stay connected'},
        # A client that names no permission is offered all of them, and the person unticks on the consent page.
        'DEFAULT_SCOPES': [*g['MCP_SCOPES'], 'offline_access'],
        'OIDC_ISS_ENDPOINT': issuer,
        'ACCESS_TOKEN_EXPIRE_SECONDS': 15 * 60,
        'REFRESH_TOKEN_EXPIRE_SECONDS': 30 * 24 * 3600,
        'ROTATE_REFRESH_TOKEN': True,
        'REFRESH_TOKEN_REUSE_PROTECTION': True,
        # A client whose refresh reply got lost may repeat it for a moment instead of losing the connection.
        'REFRESH_TOKEN_GRACE_PERIOD_SECONDS': 30,
        'PKCE_REQUIRED': True,
        'REQUEST_APPROVAL_PROMPT': 'force',
        'OAUTH2_RESPONSE_TYPES_SUPPORTED': ['code'],
        'OAUTH2_GRANT_TYPES_SUPPORTED': ['authorization_code', 'refresh_token'],
        'OAUTH2_TOKEN_ENDPOINT_AUTH_METHODS_SUPPORTED': ['none', 'client_secret_post', 'client_secret_basic'],
        # Clients on the staff member's own computer (Claude Code, MCP Inspector) return to a loopback address.
        'ALLOW_LOCALHOST_LOOPBACK': True,
        'CIMD_ENABLED': True,
        'CIMD_METADATA_FETCHER': 'mcp_access.clients.ClientDocuments',
        'CIMD_REGISTRATION_PERMISSION_CLASSES': ('oauth2_provider.cimd.HostAllowlistCIMDPermission',),
        'CIMD_ALLOWED_HOSTS': _list('MCP_CLIENT_HOSTS', DEFAULT_CLIENT_HOSTS),
        # Open registration lets anyone create client rows. Off unless a client supports nothing else.
        'DCR_ENABLED': os.environ.get('MCP_OPEN_REGISTRATION', '0') == '1',
        'DCR_REGISTRATION_PERMISSION_CLASSES': ('oauth2_provider.dcr.AllowAllDCRPermission',),
        **{f'COMPLIANT_BCP_RFC9700_{x}': True for x in (
            'IMPLICIT_GRANT', 'PASSWORD_GRANT', 'PKCE_METHOD', 'ACCESS_TOKEN_TRANSPORT', 'AUTHZ_RESPONSE_ISS',
            'TOKEN_STORAGE', 'REFRESH_TOKEN', 'REDIRECT_URI_MATCHING', 'PKCE_REQUIRED')},
    }


def same_url(a, b):
    a, b = urlsplit(str(a)), urlsplit(str(b))
    return ((a.scheme.lower(), a.netloc.lower(), a.path.rstrip('/'), a.query)
            == (b.scheme.lower(), b.netloc.lower(), b.path.rstrip('/'), b.query))


def is_our_resource(value):
    return same_url(value, settings.MCP_PUBLIC_URL)
