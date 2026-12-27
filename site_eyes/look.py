"""One look at one page with a browser of its own. Started by server.py, which ends it when its time is up. Reads the job from stdin, answers on stdout.

The browser can reach one host at one checked address (--host-resolver-rules: everything else does not exist for it, also not after a redirect or
as a bare IP address). On top of that only GET and HEAD leave it. It has no cookies, no storage from before, and agrees to nothing.
"""
import base64
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import parse_qs, unquote, urldefrag, urlsplit

from playwright.sync_api import Error, sync_playwright

from rules import DEVICES, Refused, Site

READER = Path(__file__).with_name('page.js').read_text()
AGENT = {True: 'Mozilla/5.0 (Linux; Android 15; Pixel 9) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{} Mobile Safari/537.36 SiteEyes/1.0',
         False: 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{} Safari/537.36 SiteEyes/1.0'}
LOOK = 'site-look'     # the block with the site's colours and spacing (api/look.py)
MAX_HEIGHT, MAX_LINES, MAX_LINKS = 40_000, 500, 60
FROM_ELSEWHERE = ('image', 'font', 'stylesheet', 'media')


def _texts(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, (dict, list)):
        for x in value.values() if isinstance(value, dict) else value:
            yield from _texts(x)


class Look:
    def __init__(self, site, job):
        self.site, self.job, self.end = site, job, time.monotonic() + job['seconds']
        self.device = DEVICES[job['device']]
        self.kept_in, self.failed, self.errors, self.steps = {}, [], [], []
        self.secret = None      # the words of the drafts, from the moment they are on the page

    def left(self, keep=0.0):
        return max(0.05, self.end - time.monotonic() - keep)

    def ms(self, most, keep=2.0):
        return 1000 * min(most, self.left(keep))

    # ------------------------------------------------------------ what may leave

    def _keep_in(self, why, url):
        u = urlsplit(url)
        self.kept_in.setdefault(why, set()).add(f'{u.hostname or ""}{u.path}'[:120])

    def _route(self, route):
        r = route.request
        why = None
        if r.method not in ('GET', 'HEAD'):
            why = 'sends_data'
        elif r.is_navigation_request() and (not self.site.same(r.url) or self.site.is_closed(urlsplit(r.url).path) or urlsplit(r.url).query):
            why = 'leaves_the_page'
        elif not self.site.same(r.url) and not (urlsplit(r.url).scheme == 'https' and urlsplit(r.url).hostname in self.site.extra_hosts and r.resource_type in FROM_ELSEWHERE):
            why = 'other_host'
        elif 'next-router-prefetch' in r.headers or 'prefetch' in (r.headers.get('sec-purpose') or r.headers.get('purpose') or ''):
            return route.abort('blockedbyclient')   # other pages, fetched ahead: not this page's business
        elif self.secret is not None and self._could_tell(r):
            why = 'sends_data'
        if why:
            self._keep_in(why, r.url)
            # "aborted" leaves the page as it stands; the other word would put an error page in its place.
            return route.abort('aborted' if r.is_navigation_request() else 'blockedbyclient')
        route.continue_()

    def _could_tell(self, r):
        """With a draft on the page nothing may carry its words away, not in an address either: only the files a page needs to look right are fetched."""
        u = urlsplit(r.url)
        if r.resource_type not in (*FROM_ELSEWHERE, 'script'):
            return True
        resized = u.path == '/_next/image' and set(parse_qs(u.query)) <= {'url', 'w', 'q'}     # a picture of the draft, made smaller
        words = unquote(unquote(r.url)).lower().replace('+', ' ')
        return bool(u.query) and not resized or any(w in words for w in self.secret)

    def _ours(self, url):
        """Was this the page's own trouble, or only something we kept in?"""
        u = urlsplit(url)
        return self.site.same(url) and not any(f'{u.hostname or ""}{u.path}'[:120] in s for s in self.kept_in.values())

    def _finished(self, response):
        if response.status >= 400 and self.site.same(response.url) and response.request.resource_type != 'document':
            self.failed.append({'address': response.url[:300], 'what': response.request.resource_type, 'why': f'answered {response.status}'})

    def _failed(self, request):
        if self._ours(request.url) and 'prefetch' not in str(request.headers) and request.failure not in ('net::ERR_ABORTED', 'net::ERR_BLOCKED_BY_CLIENT'):
            self.failed.append({'address': request.url[:300], 'what': request.resource_type, 'why': request.failure or 'failed'})

    def _said(self, message):
        where = (message.location or {}).get('url', '')
        # The browser repeats every failed request here; those are listed as requests, and the ones we kept in are not the page's fault.
        if message.type == 'error' and 'ERR_BLOCKED_BY_CLIENT' not in message.text and not message.text.startswith('Failed to load resource'):
            self.errors.append({'message': message.text[:400], 'where': where[:200]})

    # ------------------------------------------------------------ the browser

    def open(self, p):
        port, ip = self.site.port, self.site.address()
        rules = [f'MAP {self.site.host}:{port} {f"[{ip}]" if ":" in ip else ip}:{port}']
        for host in self.site.extra_hosts:
            try:
                rules.append(f'MAP {host}:443 {self.site.address(host, 443)}:443')
            except Refused:
                pass
        self.ip = ip
        args = [f'--host-resolver-rules={", ".join(rules)}, MAP * ~NOTFOUND', '--disable-dev-shm-usage', '--disable-quic', '--force-webrtc-ip-handling-policy=disable_non_proxied_udp',
                '--js-flags=--max-old-space-size=256', '--renderer-process-limit=1']
        if self.site.test_spki:
            args.append(f'--ignore-certificate-errors-spki-list={self.site.test_spki}')
        self.browser = p.chromium.launch(args=args)
        d = self.device
        self.context = self.browser.new_context(
            viewport={'width': d['width'], 'height': d['height']}, device_scale_factor=d['scale'], is_mobile=d['touch'], has_touch=d['touch'], reduced_motion='reduce',
            service_workers='block', accept_downloads=False, user_agent=AGENT[d['touch']].format(self.browser.version.split('.')[0] + '.0.0.0'))
        self.page = self.context.new_page()
        self.context.on('page', lambda extra: extra.close())
        self.context.route('**/*', self._route)
        self.context.route_web_socket('**/*', lambda ws: (self._keep_in('sends_data', ws.url), ws.close()))
        self.page.on('response', self._finished)
        self.page.on('requestfailed', self._failed)
        self.page.on('console', self._said)
        self.page.on('pageerror', lambda e: self.errors.append({'message': str(e)[:400], 'where': ''}))

    def go(self, path, whole=True):
        """Open the page. `whole`: with everything on it, as far as time allows."""
        try:
            response = self.page.goto(self.site.url + path, wait_until='commit', timeout=self.ms(12))
        except Error as exc:
            raise Refused('unreachable', 'The page did not open: ' + str(exc).split('\n')[0].replace('Page.goto: ', '')[:200]) from None
        done = True
        for state, most in (('domcontentloaded', 8), *([('load', 6), ('networkidle', 1.5)] if whole else [])):
            try:
                self.page.wait_for_load_state(state, timeout=self.ms(most, 6))
            except Error:
                done = done and state == 'networkidle'
        if not self.site.same(self.page.url) or self.site.is_closed(urlsplit(self.page.url).path):
            raise Refused('leads_away', 'This page leads somewhere that is not opened here.')
        self.page.evaluate(READER)
        if whole:
            self.page.evaluate('([n, wait]) => __eyes.scroll(n, wait)', [25, self.ms(8, 10)])     # the screenshots after it need their time too
        return {'status': response.status if response else None, 'finished_loading': done}

    def run(self):
        path, self.steps = self.site.settle(self.job['path'], self.site.address())
        with sync_playwright() as p:
            self.open(p)
            try:
                about = {'path': unquote(path), 'device': self.job['device'], **({'redirected': self.steps} if self.steps else {})}
                return {**about, **getattr(self, self.job['task'])(path)}
            finally:
                self.browser.close()

    # ------------------------------------------------------------ the tasks

    def _region(self, block):
        if not block:
            return None
        found = self.page.evaluate('b => __eyes.region(b)', block)
        if found is None:
            names = sorted({b['name'] for b in self.page.evaluate('() => __eyes.overview()')['blocks']})
            raise Refused('no_block', f'This page shows no block called {block}. It shows: {", ".join(names)[:900] or "no marked blocks"}.')
        return found

    def view(self, path):
        out = self.go(path)
        notice = self.page.evaluate('() => __eyes.hideNotice()')
        about = self.page.evaluate('() => __eyes.overview()')
        d, area = self.device, self._region(self.job['block'])
        top, tall = (max(0, area['y'] - 8), area['height'] + 16) if area else (0, about['height'])
        tall = min(tall, about['height'] - top, MAX_HEIGHT)
        parts, part = max(1, -(-tall // d['part'])), self.job['part'] or (1 if area else 0)
        if part > parts:
            raise Refused('bad_request', f'There are only {parts} parts.')

        def shot(y, high, scale):
            return base64.b64encode(self.page.screenshot(type='jpeg', quality=82, full_page=True, scale=scale, animations='disabled', timeout=self.ms(10, .5),
                                                         clip={'x': 0, 'y': y, 'width': d['width'], 'height': max(1, high)})).decode()
        if part:
            y = top + (part - 1) * d['part']
            high = min(d['part'], top + tall - y)
            pictures = [shot(y, high, 'device')]
        else:       # the whole page: strips, which the backend lays side by side
            y, high = top, tall
            pictures = [shot(at, min(2000, top + tall - at), 'css') for at in range(top, top + tall, 2000)]
        here = lambda r: r['y'] < y + high and r['y'] + r['height'] > y  # noqa: E731
        return {**out, **{k: about[k] for k in ('title', 'width', 'height')}, 'part': part, 'parts': parts, 'shows': {'y': y, 'height': high}, 'notice_hidden': notice, 'pictures': pictures,
                'blocks': [b for b in about['blocks'] if here(b)], 'text': [t for t in self.page.evaluate('n => __eyes.text(n)', MAX_LINES) if here(t)][:120],
                'images': [i for i in self.page.evaluate('n => __eyes.pictures(n)', 150) if here(i)][:40], 'wide': self.page.evaluate('() => __eyes.wide()'),
                'kept_in': self._kept_in()}

    def read(self, path):
        out = self.go(path)
        area = self._region(self.job['block'])
        about = self.page.evaluate('() => __eyes.overview()')
        text = self.page.evaluate('n => __eyes.text(n)', MAX_LINES + 1)
        if area:
            text = [t for t in text if self.job['block'] in t['blocks']]
        return {**out, **about, 'text': text[:MAX_LINES], 'more': len(text) > MAX_LINES}

    def check(self, path):
        out = self.go(path)
        facts, about = self.page.evaluate('() => __eyes.facts()'), self.page.evaluate('() => __eyes.overview()')
        text, images = self.page.evaluate('n => __eyes.text(n)', MAX_LINES), self.page.evaluate('n => __eyes.pictures(n)', 200)
        other = [i for i in images if i['state'] != 'ok' and i['address'].startswith('http') and not self._ours(i['address'])]
        trouble = [i for i in images if i['state'] != 'ok' and i not in other]
        return {**out, 'title': about['title'], 'description': about['description'], 'height': about['height'], 'h1': facts['h1'], 'language': facts['language'], 'hidden_from_search': facts['noindex'],
                'script_errors': self.errors[:20], 'failed_requests': self.failed[:30], 'pictures': {'shown': len(images), 'not_shown': trouble[:20], 'without_alt_text': [
                    i['address'] for i in images if i['alt'] is None][:20], 'on_other_hosts_not_checked': len(other)},
                'wide': self.page.evaluate('() => __eyes.wide()'), 'cut_off': [{k: t[k] for k in ('text', 'blocks', 'y')} for t in text if t.get('cut_off')][:20], 'words': [t['text'] for t in text],
                'shown_blocks': sorted({b['name'] for b in about['blocks']}), 'links': {**self._links(facts['links']), 'dead_anchors': facts['dead_anchors']}, 'kept_in': self._kept_in()}

    def preview(self, path):
        """The page as it is, then the same page with the drafts laid over it in this browser only. The website never holds or serves them."""
        out, part = self.go(path), self.job['part'] or 1
        self.page.evaluate('() => __eyes.hideNotice()')
        names = [self.job['block']] if self.job['block'] else [*self.job['drafts'].get('blocks', {}), *self.job['drafts'].get('sections', [])]

        def place(name):        # the look of the whole site has no place of its own: the page from the top
            return {'x': 0, 'y': 0, 'width': self.device['width'], 'height': self.page.evaluate('() => __eyes.overview()')['height']} if name == LOOK else self.page.evaluate('b => __eyes.region(b)', name)

        def region():
            found = [(n, r) for n in names if (r := place(n))]
            return min(found, key=lambda f: f[1]['y']) if found else None

        def state(where):
            """One picture of the changed place, and what is in it."""
            seen = {'picture': None, 'text': [], 'wide': self.page.evaluate('() => __eyes.wide()'), 'height': self.page.evaluate('() => __eyes.overview()')['height']}
            if where is None:
                return seen
            name, r = where
            top, tall = max(0, r['y'] - 8), min(r['height'] + 16, MAX_HEIGHT)
            parts = max(1, -(-tall // self.device['part']))
            y = top + (min(part, parts) - 1) * self.device['part']
            high = max(1, min(self.device['part'], top + tall - y, seen['height'] - y))
            shot = self.page.screenshot(type='jpeg', quality=82, full_page=True, scale='device', animations='disabled', timeout=self.ms(8, .5), clip={'x': 0, 'y': y, 'width': self.device['width'], 'height': high})
            inside = [t for t in self.page.evaluate('n => __eyes.text(n)', MAX_LINES) if name == LOOK or name in t['blocks']]
            images = [i for i in self.page.evaluate('n => __eyes.pictures(n)', 150) if (name == LOOK or name in i['blocks']) and i['state'] != 'ok']
            return {**seen, 'picture': base64.b64encode(shot).decode(), 'parts': parts, 'text': inside[:120], 'pictures_not_shown': images[:20]}
        self.names, first = names, region()
        before = {'block': first[0] if first else None, **state(first)}
        drafts = {k: v for k, v in self.job['drafts'].items() if k in ('blocks', 'pages')}
        self.secret = [w.strip().lower() for w in _texts(drafts) if ' ' in w.strip() and not w.strip().startswith(('/', 'http'))]
        shown = self.page.evaluate('d => __eyes.preview(d)', drafts)
        self.page.evaluate('() => __eyes.hideNotice()')
        self.page.evaluate('([n, wait]) => __eyes.scroll(n, wait)', [25, self.ms(5, 5)])
        second = (first[0], place(first[0])) if first else region()
        after = {'block': second[0] if second else None, **state(second if second and second[1] else None)}
        return {**out, 'title': self.page.title(), 'part': part, 'shown': shown, 'before': before, 'after': after}

    def words(self, path):
        """Look again and again until the words are there: a published change needs a moment to reach the page."""
        started, tries, seen = time.monotonic(), 0, {'found': 'no', 'blocks': []}
        while True:
            tries += 1
            out = self.go(path, whole=False)
            seen = self.page.evaluate('w => __eyes.find(w)', self.job['words'])
            if seen['found'] != 'no' or self.left() < 6:
                return {**out, **seen, 'times_looked': tries, 'seconds': round(time.monotonic() - started, 1)}
            self.page.wait_for_timeout(1500)

    # ------------------------------------------------------------ helpers

    def _kept_in(self):
        return {why: sorted(addresses)[:10] for why, addresses in self.kept_in.items()}

    def _links(self, links):
        """Ask every link of the site itself whether its page exists. Links with a question mark are left alone: opening one may count something."""
        own, outside, left_out = {}, set(), 0
        for link in links:
            url = urldefrag(link)[0]
            u = urlsplit(url)
            if u.scheme not in ('http', 'https'):
                continue
            if not self.site.same(url):
                outside.add(url)
                continue
            try:
                own[self.site.path(u.path or '/') if not u.query else self.site.path('?')] = url
            except Refused:
                left_out += 1

        def ask(path):
            try:
                settled, _ = self.site.settle(path, self.ip)
                status, _ = self.site.head(settled, self.ip)
                return path, None if status < 400 or status in (401, 403, 405, 429, 501) else f'answered {status}'
            except Refused as exc:
                return path, exc.message if exc.code == 'redirect_loop' else None
            except OSError:
                return path, 'did not answer'
        broken, asked, todo = [], 0, sorted(own)[:MAX_LINKS]
        pool = ThreadPoolExecutor(6)
        try:
            for done in as_completed([pool.submit(ask, p) for p in todo], timeout=self.left(1.5)):
                path, why = done.result()
                asked += 1
                if why:
                    broken.append({'path': unquote(path), 'why': why})
        except TimeoutError:
            pass
        finally:
            pool.shutdown(wait=False, cancel_futures=True)
        return {'checked': asked, 'broken': broken, 'not_checked': len(own) - asked + left_out, 'to_other_websites_not_checked': len(outside)}


def main():
    job = json.load(sys.stdin)
    try:
        answer = Look(Site.from_env(), job).run()
    except Refused as exc:
        answer = {'refused': [exc.code, exc.message]}
    sys.stdout.write(json.dumps(answer))
    sys.stdout.flush()
    import os
    os._exit(0)     # do not wait for a link that never answers


if __name__ == '__main__':
    main()
