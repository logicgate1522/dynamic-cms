"""Environment, checked at start: a wrong setting stops the service instead of weakening it."""
import os
from dataclasses import dataclass, field
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Config:
    name: str
    public_url: str            # what people paste into Claude or ChatGPT, e.g. https://mcp.example.com/mcp
    issuer_url: str            # the Django site that signs people in, e.g. https://api.example.com
    django_url: str            # the same Django on the private network, e.g. http://backend:8000
    service_token: str = field(repr=False)
    bind: str = '127.0.0.1'
    port: int = 8100
    timeout: float = 30.0

    def __post_init__(self):
        if len(self.service_token) < 32:
            raise SystemExit('MCP_SERVICE_TOKEN must be the same random value as in Django, at least 32 characters.')
        for label, value in (('MCP_PUBLIC_URL', self.public_url), ('MCP_ISSUER_URL', self.issuer_url), ('DJANGO_INTERNAL_URL', self.django_url)):
            if urlsplit(value).scheme not in ('http', 'https') or not urlsplit(value).netloc:
                raise SystemExit(f'{label} must be a full address.')
        local = urlsplit(self.public_url).hostname in ('localhost', '127.0.0.1')
        if not local and not (self.public_url.startswith('https://') and self.issuer_url.startswith('https://')):
            raise SystemExit('MCP_PUBLIC_URL and MCP_ISSUER_URL must use https://.')

    @property
    def path(self):
        return urlsplit(self.public_url).path or '/mcp'

    @property
    def base_url(self):
        parts = urlsplit(self.public_url)
        return f'{parts.scheme}://{parts.netloc}'

    @property
    def allowed_hosts(self):
        # The second pair is the container's own health check.
        return [urlsplit(self.public_url).netloc, '127.0.0.1', f'127.0.0.1:{self.port}']

    @property
    def allowed_origins(self):
        return [self.base_url, 'https://claude.ai', 'https://claude.com', 'https://chatgpt.com']

    @classmethod
    def from_env(cls):
        e = os.environ
        return cls(name=e.get('MCP_PROJECT', 'Website'), public_url=e.get('MCP_PUBLIC_URL', 'http://localhost:8100/mcp').rstrip('/'),
                   issuer_url=e.get('MCP_ISSUER_URL', 'http://localhost:8000').rstrip('/'),
                   django_url=e.get('DJANGO_INTERNAL_URL', 'http://localhost:8000').rstrip('/'), service_token=e.get('MCP_SERVICE_TOKEN', ''),
                   bind=e.get('MCP_BIND', '127.0.0.1'), port=int(e.get('MCP_PORT', '8100')), timeout=float(e.get('MCP_TIMEOUT_SECONDS', '30')))
