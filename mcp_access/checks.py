from django.conf import settings
from django.core.checks import Error, Warning, register


# Storage where anybody can open an account: a whole domain of it would let a tricked assistant send data to a stranger.
RENTED = ('.windows.net', '.azureedge.net', '.azurefd.net', '.amazonaws.com', '.cloudfront.net', '.googleapis.com', '.r2.dev', '.workers.dev', '.digitaloceanspaces.com')


@register()
def mcp_configuration(app_configs, **kwargs):
    from . import registry
    out = []
    try:
        registry.capabilities()
    except registry.RegistryError as exc:
        out.append(Error(str(exc), id='mcp.E001'))
    if not settings.MCP_ENABLED:
        return out
    if len(settings.MCP_SERVICE_TOKEN) < 32:
        out.append(Error('MCP_SERVICE_TOKEN must be a random value of at least 32 characters.', id='mcp.E002'))
    if settings.MCP_EYES_URL and (len(settings.MCP_EYES_TOKEN) < 32 or settings.MCP_EYES_TOKEN == settings.MCP_SERVICE_TOKEN):
        out.append(Error('MCP_EYES_TOKEN must be a random value of its own, at least 32 characters.', id='mcp.E004'))
    if wide := [h for h in settings.MCP_FILE_HOSTS if h.startswith('.') and h.endswith(RENTED)]:
        out.append(Error(f'MCP_FILE_HOSTS: anybody can rent a name under {", ".join(wide)}. Give the exact host.', id='mcp.E005'))
    if not settings.DEBUG:
        for name in ('MCP_ISSUER_URL', 'MCP_PUBLIC_URL'):
            if not getattr(settings, name).startswith('https://'):
                out.append(Error(f'{name} must be an https:// address in production.', id='mcp.E003'))
    if settings.OAUTH2_PROVIDER.get('DCR_ENABLED'):
        out.append(Warning('Open client registration is on (MCP_OPEN_REGISTRATION=1).', id='mcp.W001'))
    return out
