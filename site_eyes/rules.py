"""What may be opened. Everything here is decided from the service's own settings and from a path, never from an address in a request."""
import http.client
import ipaddress
import os
import re
import socket
import ssl
from dataclasses import dataclass, field
from urllib.parse import quote, unquote, urljoin, urlsplit

DEVICES = {  # width, height, pixels per point, phone or tablet; `part`: how much of a page one picture shows
    'phone': {'width': 390, 'height': 844, 'scale': 2, 'touch': True, 'part': 780},
    'tablet': {'width': 820, 'height': 1180, 'scale': 1.4, 'touch': True, 'part': 1100},
    'desktop': {'width': 1280, 'height': 800, 'scale': 1.2, 'touch': False, 'part': 1000},
}
# Never opened, whatever the project: signing in, staff pages, and addresses that do something when they are read.
CLOSED = ('/admin', '/api', '/cms', '/mcp-admin', '/oauth')


class Refused(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


def _list(name):
    return tuple(x.strip() for x in os.environ.get(name, '').split(',') if x.strip())


@dataclass(frozen=True)
class Site:
    url: str
    closed: tuple = ()
    extra_hosts: tuple = ()     # other hosts the pages take pictures, fonts and styles from
    private: bool = False       # the site itself has a private address (a project on this computer)
    test_ca: str = field(default='', repr=False)   # a certificate made for a test machine
    test_spki: str = ''

    @classmethod
    def from_env(cls):
        e = os.environ
        site = cls(e.get('EYES_SITE_URL', '').rstrip('/'), (*CLOSED, *(p.rstrip('/').lower() for p in _list('EYES_CLOSED_PATHS'))), tuple(h.lower() for h in _list('EYES_EXTRA_HOSTS')),
                   e.get('EYES_PRIVATE_SITE') == '1', e.get('EYES_TEST_CA', ''), e.get('EYES_TEST_SPKI', ''))
        u = urlsplit(site.url)
        if u.scheme not in ('http', 'https') or not u.hostname or u.path or u.query or u.username:
            raise SystemExit('EYES_SITE_URL must be the address of the website, for example https://www.example.com')
        if u.scheme == 'http' and not site.local:
            raise SystemExit('EYES_SITE_URL must use https://.')
        if any(not re.fullmatch(r'[a-z0-9.-]+', h) for h in site.extra_hosts):
            raise SystemExit('EYES_EXTRA_HOSTS takes host names only.')
        return site

    @property
    def host(self):
        return urlsplit(self.url).hostname

    @property
    def port(self):
        u = urlsplit(self.url)
        return u.port or (443 if u.scheme == 'https' else 80)

    @property
    def local(self):
        return self.private or self.host in ('localhost', '127.0.0.1') or self.host.endswith(('.localhost', '.test'))

    def is_closed(self, path):
        path = unquote(path).lower()
        return any(path == c or path.startswith(c + '/') for c in self.closed)

    def path(self, path):
        """The path as it will be opened, or Refused. A question mark may count a visit or a referral, so none is allowed."""
        plain = unquote(path) if isinstance(path, str) else ''
        if (not plain.startswith('/') or len(path) > 500 or plain.startswith('//') or re.search(r'[\\?#%;\s\x00-\x1f\x7f]|//|/\.', plain)):
            raise Refused('bad_path', 'Give the path of a page on this website, such as /about, without a question mark.')
        if self.is_closed(plain):
            raise Refused('closed', 'This part of the website is not for looking at.')
        return quote(plain, safe='/~@!$&\'()*+,=:-._')

    def same(self, url):
        u, s = urlsplit(url), urlsplit(self.url)
        return (u.scheme, u.hostname, u.port or (443 if u.scheme == 'https' else 80)) == (s.scheme, s.hostname, self.port)

    def address(self, host=None, port=None):
        """The one internet address of a host, checked. The browser is tied to it, so a later change of DNS leads nowhere."""
        try:
            found = [ipaddress.ip_address(r[4][0].split('%')[0]) for r in socket.getaddrinfo(host or self.host, port or self.port, type=socket.SOCK_STREAM)]
        except (OSError, ValueError):
            raise Refused('unreachable', 'The website could not be found.') from None
        if not (self.local and host in (None, self.host)) and any(not ip.is_global or ip.is_multicast for ip in found):
            raise Refused('private_address', 'The website\'s name leads to a private address. It was not opened.')
        return str(sorted(found, key=lambda ip: ip.version)[0])

    def head(self, path, ip, timeout=4):
        """(status, address it leads to) of one page, over the same checked address. Sends nothing but the question."""
        if urlsplit(self.url).scheme == 'https':
            context = ssl.create_default_context(cafile=self.test_ca or None)
            c = http.client.HTTPSConnection(self.host, self.port, timeout=timeout, context=context)
        else:
            c = http.client.HTTPConnection(self.host, self.port, timeout=timeout)
        c._create_connection = lambda address, *a, **k: socket.create_connection((ip, self.port), *a, **k)
        try:
            c.request('HEAD', path, headers={'User-Agent': 'SiteEyes/1.0', 'Accept': 'text/html,*/*'})
            r = c.getresponse()
            return r.status, r.getheader('Location') or ''
        finally:
            c.close()

    def settle(self, path, ip):
        """Follow the site's own redirects, one checked step at a time: (final path, steps)."""
        steps = []
        for _ in range(6):
            try:
                status, to = self.head(path, ip)
            except (OSError, http.client.HTTPException):
                return path, steps      # the browser will say what is wrong
            if status not in (301, 302, 303, 307, 308) or not to:
                return path, steps
            to = urljoin(self.url + path, to)
            if not self.same(to):
                raise Refused('leads_away', f'This page leads to another website ({urlsplit(to).hostname}). It was not opened.')
            path = self.path(urlsplit(to).path or '/')
            steps.append(unquote(path))
        raise Refused('redirect_loop', 'This page keeps redirecting.')
