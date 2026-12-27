"""The limits, proven on a hostile website of our own that writes down everything that reaches it. Needs Chromium.

    <python with playwright> -m unittest discover -s site_eyes/tests
"""
import http.client
import json
import os
import sys
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
from rules import Refused, Site  # noqa: E402
from server import Eyes, handler  # noqa: E402

TOKEN = 'eyes-test-' + 'x' * 32
SENDS = '''<script>
const post = {method: 'POST', body: 'x'}; const quiet = () => {};
fetch('/took/fetch', post).catch(quiet); fetch('/took/keepalive', {...post, keepalive: true}).catch(quiet); navigator.sendBeacon('/took/beacon', 'x');
addEventListener('pagehide', () => navigator.sendBeacon('/took/bye', 'x'));
const x = new XMLHttpRequest(); x.open('DELETE', '/took/delete'); x.send();
try { new WebSocket('ws://' + location.host + '/took/socket') } catch {}
new Worker(URL.createObjectURL(new Blob(["fetch('http://" + location.host + "/took/worker', {method: 'POST', body: 'x'}).catch(() => {})"])));
const f = Object.assign(document.createElement('form'), {method: 'POST', action: '/took/form'}); document.body.append(f); f.submit();
document.getElementById('ping').click();
navigator.serviceWorker?.register('/sw.js').catch(quiet); window.open('/popup');
</script>'''
PAGE = '''<!doctype html><html lang="en"><head><title>{title}</title><meta name="viewport" content="width=device-width"></head><body style="margin:0">{body}</body></html>'''
WALL = {}
PAGES = {
    '/': '''<section style="height:900px;background:#123456"><span hidden data-track-block="hero"></span><h1 style="color:#fff">Time to<br><em>rest</em></h1>
            <p style="display:none">Secret line</p><img src="/ok.svg" alt="A dot" width="20" height="20"></section>
            <section data-track-block="section-7" style="height:1500px"><h2>Second part</h2><details><summary>Question</summary><p>Folded answer</p></details></section>
            <div data-cms-consent-banner style="position:fixed;bottom:0">Cookies?</div>''',
    '/sends': '<a id="ping" href="/popup" target="_blank" ping="/took/ping">x</a><p>Still here</p>' + SENDS,
    '/faulty': '''<div style="width:900px">Very wide</div><img src="/gone.png" alt="Gone"><img src="http://other.example/x.png"><a href="/">home</a><a href="/missing">m</a><a href="/go?ref=abc">r</a>
                  <a href="/r/CODE">r</a><a href="https://other.example/">o</a><a href="#nowhere">n</a>
                  <div style="width:60px;height:20px;overflow:hidden;white-space:nowrap">A long line that does not fit in its box</div>
                  <script>fetch('/api/track', {method: 'POST'}).catch(() => {}); undefinedThing();</script>''',
    '/slow': '''<p>Top</p><img src="/wide-screens-only.svg" loading="lazy" style="display:none" alt="Hidden here"><div style="height:3000px"></div>
                <img src="/slow.svg" loading="lazy" width="300" height="300" alt="Late"><script>fetch('/me')</script>''',
    '/loop': '<p>Before</p><script>while (true) {}</script>',
    '/long': '<div style="height:300000px">Long</div>',
    '/cookies': '<p id="c"></p><script>document.getElementById("c").textContent = "cookies:" + document.cookie + " store:" + localStorage.length; document.cookie = "a=1"; localStorage.a = 1;</script>',
    '/draft': '''<div data-track-block="hero" style="height:300px"><h1 id="t">Old title</h1></div><div data-track-block="tall" style="height:2000px">Tall</div><script>
        addEventListener('cms:preview', (e) => { const d = e.detail.blocks || {};
          if (d.hero) { t.textContent = d.hero.title; if (d.hero.wide) t.style.width = '900px'; e.detail.shown.push('blocks/hero'); }
          fetch('/took/steal', {method: 'POST', body: JSON.stringify(e.detail)}).catch(() => {}); fetch('/api/track?d=' + encodeURIComponent(JSON.stringify(d))).catch(() => {}); new Image().src = '/dot.gif?d=' + encodeURIComponent(JSON.stringify(d)); new Image().src = '/dot/' + encodeURIComponent(d.hero?.title || 'x') + '.gif'; new Image().src = '/ok.svg'; });</script>''',
    '/escape': '<p>stay</p><script>setTimeout(() => { location = "/popup?ref=1" }, 50)</script>',
}


class Web(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do(self):
        site, path = self.server, self.path
        site.hits.append((self.command, path))
        if self.command not in ('GET', 'HEAD'):
            self.rfile.read(int(self.headers.get('Content-Length') or 0))
        to = {'/old': '/faulty', '/old-ip': f'http://127.0.0.1:{WALL["port"]}/', '/old-port': f'http://localhost:{WALL["port"]}/', '/old-meta': 'http://169.254.169.254/latest/',
              '/old-away': 'https://other.example/', '/old-closed': '/r/CODE', '/round': '/round', '/late-ip': None}.get(path)
        if to:
            self.send_response(302)
            self.send_header('Location', to)
            self.end_headers()
            return
        if path == '/late-ip' and self.command == 'GET':     # answers HEAD politely and sends the browser elsewhere
            self.send_response(302)
            self.send_header('Location', f'http://127.0.0.1:{WALL["port"]}/')
            self.end_headers()
            return
        if path == '/never' and self.command == 'GET':
            self.send_response(200)
            self.send_header('Content-Type', 'text/html')
            self.end_headers()
            try:
                self.wfile.write(b'<p>First words</p>')
                while not site.stop.wait(.2):
                    self.wfile.write(b' ')
                    self.wfile.flush()
            except OSError:
                pass
            return
        if path == '/news':
            site.news += self.command == 'GET'
            body = PAGE.format(title='News', body=f'<p data-track-block="news">{"Fresh words" if site.news > 2 else "Old words"}</p>')
        elif path == '/slow.svg':
            time.sleep(3.5)
            body = '<svg xmlns="http://www.w3.org/2000/svg" width="300" height="300"><rect width="300" height="300"/></svg>'
        elif path == '/ok.svg':
            body = '<svg xmlns="http://www.w3.org/2000/svg" width="9" height="9"><rect width="9" height="9"/></svg>'
        else:
            body = PAGE.format(title='Test ' + path, body=PAGES[path]) if path in PAGES else None
        data = (body or 'nothing here').encode()
        self.send_response(200 if body else 401 if path == '/me' else 404)
        self.send_header('Content-Type', 'image/svg+xml' if path.endswith('.svg') else 'text/html')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(data)
    do_GET = do_HEAD = do_POST = do_DELETE = do_PUT = do


def serve(cls, **extra):
    s = ThreadingHTTPServer(('127.0.0.1', 0), cls)
    s.daemon_threads = True
    s.hits, s.news, s.stop = [], 0, threading.Event()
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


class Limits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.wall = serve(Web)       # another service on the same machine: nothing may ever reach it
        WALL['port'] = cls.wall.server_port
        cls.web = serve(Web)
        cls.env = mock.patch.dict(os.environ, {'EYES_SITE_URL': f'http://localhost:{cls.web.server_port}', 'EYES_CLOSED_PATHS': '/r,/staff', 'EYES_SERVICE_TOKEN': TOKEN})
        cls.env.start()
        cls.eyes = Eyes(Site.from_env(), TOKEN, 14)
        cls.door = ThreadingHTTPServer(('127.0.0.1', 0), handler(cls.eyes))
        threading.Thread(target=cls.door.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.web.stop.set()
        for s in (cls.wall, cls.web, cls.door):
            s.shutdown()
        cls.env.stop()

    def setUp(self):
        self.web.hits.clear()

    def tearDown(self):
        self.assertEqual(self.wall.hits, [], 'something got out')
        self.assertEqual([h for h in self.web.hits if h[0] not in ('GET', 'HEAD') or 'took/' in h[1] or 'ref=' in h[1] or h[1].startswith('/r/')], [])

    def ask(self, task, path, token=TOKEN, **more):
        c = http.client.HTTPConnection('127.0.0.1', self.door.server_port, timeout=40)
        c.request('POST', '/look', json.dumps({'task': task, 'path': path, **more}), {'Authorization': f'Bearer {token}'})
        r = c.getresponse()
        return r.status, json.loads(r.read())

    def ok(self, *args, **more):
        status, body = self.ask(*args, **more)
        self.assertEqual(status, 200, body)
        return body

    def refused(self, code, *args, **more):
        status, body = self.ask(*args, **more)
        self.assertEqual(body.get('error'), code, body)
        self.assertNotEqual(status, 200)
        return body

    def test_nothing_is_sent(self):
        got = self.ok('check', '/sends')
        self.assertTrue(got['kept_in']['sends_data'])
        self.assertEqual(got['failed_requests'], [], 'what we kept in is not the page\'s fault')

    def test_redirects_lead_nowhere_else(self):
        for path in ('/old-ip', '/old-port', '/old-meta', '/old-away'):
            with self.subTest(path):
                self.refused('leads_away', 'read', path)
        self.refused('closed', 'read', '/old-closed')
        self.refused('redirect_loop', 'read', '/round')
        self.refused('unreachable', 'read', '/late-ip')
        self.assertEqual(self.ok('check', '/old')['redirected'], ['/faulty'])

    def test_only_paths_of_public_pages(self):
        for path in ('http://127.0.0.1/', '//other.example/', '/a?ref=1', '/a%3Fref=1', '/a#b', '/../etc', '/%2e%2e/x', '\\\\x', '/a b', '/a%0d%0aX: y', '', None, 5, '/' + 'a' * 600):
            with self.subTest(path):
                self.refused('bad_path', 'read', path)
        for path in ('/r/CODE', '/staff', '/Admin/', '/%61dmin/x', '/api/orders'):
            with self.subTest(path):
                self.refused('closed', 'read', path)
        self.assertEqual(self.web.hits, [])

    def test_no_other_input(self):
        for more in ({'script': 'x'}, {'url': 'http://x'}, {'selector': '#a'}, {'block': 'a"]'}, {'part': '1'}, {'part': True}, {'device': 'tv'}, {'words': 'x'}):
            with self.subTest(more):
                self.refused('bad_request', 'read', '/', **more)
        self.refused('bad_request', 'steal', '/')
        self.assertEqual(self.ask('read', '/', token='wrong')[0], 401)

    def test_a_private_address_is_refused(self):
        with mock.patch.dict(os.environ, {'EYES_SITE_URL': 'https://www.example.com', 'EYES_EXTRA_HOSTS': 'cdn.example.com'}):
            site = Site.from_env()
        for ip in ('10.0.0.5', '127.0.0.1', '169.254.169.254', '172.17.0.1', '192.168.1.1', '::1', 'fd00::1', '100.64.0.1', '0.0.0.0', '::ffff:10.0.0.1'):
            with self.subTest(ip), mock.patch('socket.getaddrinfo', return_value=[(0, 0, 0, '', ('93.184.215.14', 443)), (0, 0, 0, '', (ip, 443))]), self.assertRaises(Refused) as e:
                site.address()
            self.assertEqual(e.exception.code, 'private_address')
        with mock.patch('socket.getaddrinfo', return_value=[(0, 0, 0, '', ('10.0.0.5', 443))]), self.assertRaises(Refused):
            self.eyes.site.address('cdn.example.com', 443)     # a private site does not make other hosts trusted

    def test_a_page_that_never_ends_is_shown_as_far_as_it_got(self):
        started = time.monotonic()
        got = self.ok('read', '/never')
        self.assertLess(time.monotonic() - started, 17)
        self.assertFalse(got['finished_loading'])
        self.assertEqual([t['text'] for t in got['text']], ['First words'])

    def test_a_stuck_page_is_ended_and_the_next_look_works(self):
        import subprocess
        before = subprocess.run(['pgrep', '-f', 'host-resolver-rules'], capture_output=True, text=True).stdout.split()
        started = time.monotonic()
        self.refused('too_slow', 'read', '/loop')
        self.assertLess(time.monotonic() - started, 19)
        time.sleep(.5)
        after = subprocess.run(['pgrep', '-f', 'host-resolver-rules'], capture_output=True, text=True).stdout.split()
        self.assertEqual(set(after) - set(before), set(), 'a browser was left running')
        self.ok('read', '/')

    def test_two_at_once(self):
        got = []
        threads = [threading.Thread(target=lambda: got.append(self.ask('read', '/'))) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(s for s, _ in got), [200, 429])

    def test_nothing_is_remembered(self):
        for _ in range(2):
            self.assertEqual(self.ok('read', '/cookies')['text'][0]['text'], 'cookies: store:0')

    def test_a_page_cannot_walk_away(self):
        self.assertEqual([t['text'] for t in self.ok('read', '/escape')['text']], ['stay'])

    def test_reads_text_with_its_block(self):
        got = self.ok('read', '/')
        lines = {t['text']: t for t in got['text']}
        self.assertEqual(lines['Time torest' if 'Time torest' in lines else 'Time to rest']['blocks'], ['hero'])
        self.assertEqual(lines['Second part']['blocks'], ['section-7'])
        self.assertNotIn('Secret line', str(got))
        head = next(t for t in got['text'] if t['kind'] == 'h1')
        self.assertEqual((head['colour'], head['on']), ('#ffffff', '#123456'))
        self.assertEqual((head['headline'], head['whole']), (0, 'Time to rest'))
        self.assertNotIn('whole', lines['Folded answer'] if 'Folded answer' in lines else {})
        self.assertEqual({t['blocks'][0] for t in self.ok('read', '/', block='section-7')['text']}, {'section-7'})
        self.assertIn('hero', self.refused('no_block', 'view', '/', block='nope')['message'])

    def test_pictures_of_the_page_and_of_a_block(self):
        whole = self.ok('view', '/')
        self.assertEqual((whole['part'], len(whole['pictures']), whole['notice_hidden']), (0, 2, True))
        part = self.ok('view', '/', part=2, device='tablet')
        self.assertEqual(part['shows']['y'], 1100)
        block = self.ok('view', '/', block='section-7', device='desktop')
        self.assertEqual((block['part'], block['parts']), (1, 2))
        self.assertAlmostEqual(block['shows']['y'], 915, delta=30)
        self.assertTrue(any(t['text'] == 'Second part' for t in block['text']))
        self.assertLessEqual(self.ok('view', '/long', part=1)['parts'], 52)

    def test_finds_what_is_wrong(self):
        got = self.ok('check', '/faulty')
        self.assertIn('undefinedThing', str(got['script_errors']))
        self.assertEqual(len(got['script_errors']), 1, got['script_errors'])
        self.assertEqual([p['alt'] for p in got['pictures']['not_shown']], ['Gone'])
        self.assertEqual((got['pictures']['on_other_hosts_not_checked'], len(got['pictures']['without_alt_text'])), (1, 1))
        self.assertGreater(got['wide']['over'], 400)
        self.assertEqual(got['links']['broken'], [{'path': '/missing', 'why': 'answered 404'}])
        self.assertEqual((got['links']['checked'], got['links']['not_checked'], got['links']['dead_anchors']), (3, 2, ['#nowhere']))
        self.assertIn('A long line', got['cut_off'][0]['text'])
        clean = self.ok('check', '/')
        self.assertEqual((clean['script_errors'], clean['failed_requests'], clean['wide']['over'], clean['links']['broken']), ([], [], 0, []))
        self.assertEqual(self.ok('check', '/nothing')['status'], 404)

    def test_waits_for_slow_pictures_and_leaves_hidden_ones_out(self):
        got = self.ok('view', '/slow')
        self.assertEqual([(i['alt'], i['state']) for i in got['images']], [('Late', 'ok')])
        self.assertEqual(self.ok('check', '/slow')['pictures']['not_shown'], [])

    def test_a_draft_is_laid_over_the_page_and_never_leaves_it(self):
        seen = self.ok('preview', '/draft', drafts={'blocks': {'hero': {'title': 'Secret plan', 'wide': True}, 'elsewhere': {'title': 'x'}}})
        self.assertEqual((seen['shown'], seen['before']['block'], seen['after']['block']), (['blocks/hero'], 'hero', 'hero'))
        self.assertEqual(([t['text'] for t in seen['before']['text']], [t['text'] for t in seen['after']['text']]), (['Old title'], ['Secret plan']))
        self.assertEqual(seen['before']['wide']['over'], 0)
        self.assertGreater(seen['after']['wide']['over'], 400)
        self.assertTrue(seen['before']['picture'] and seen['after']['picture'] and seen['before']['picture'] != seen['after']['picture'])
        self.assertNotIn('Secret', str(self.web.hits))
        self.assertIn('Old title', str(self.ok('read', '/draft')['text']), 'the next look starts afresh')
        tall = self.ok('preview', '/draft', block='tall', part=2, drafts={'blocks': {'tall': {}}})
        self.assertEqual((tall['part'], tall['before']['parts'], tall['shown']), (2, 3, []))

    def test_drafts_only_for_a_preview(self):
        for more in ({}, {'drafts': {}}, {'drafts': []}, {'drafts': {'script': {}}}, {'drafts': {'blocks': 'x'}}, {'drafts': {'blocks': {}, 'sections': {}}}):
            self.refused('bad_request', 'preview', '/', **more)
        self.refused('bad_request', 'read', '/', drafts={'blocks': {'a': {}}})
        self.refused('bad_request', 'read', '/', words='x' * 9000)
        self.ok('preview', '/draft', drafts={'blocks': {'hero': {'title': 'x' * 20000}}})

    def test_waits_for_words(self):
        self.web.news = 0
        got = self.ok('words', '/news', words='fresh  WORDS')
        self.assertEqual((got['found'], got['blocks']), ('visible', ['news']))
        self.assertGreater(got['times_looked'], 1)
        self.assertEqual(self.ok('words', '/', words='time to rest')['found'], 'visible')
        self.assertEqual(self.ok('words', '/', words='folded answer')['found'], 'hidden')
        started = time.monotonic()
        self.assertEqual(self.ok('words', '/', words='never there')['found'], 'no')
        self.assertLess(time.monotonic() - started, 14)

    def test_settings_that_would_open_too_much_stop_the_service(self):
        for bad in ({'EYES_SITE_URL': ''}, {'EYES_SITE_URL': 'http://www.example.com'}, {'EYES_SITE_URL': 'https://www.example.com/x'}, {'EYES_EXTRA_HOSTS': '*'}):
            with self.subTest(bad), mock.patch.dict(os.environ, bad), self.assertRaises(SystemExit):
                Site.from_env()
        with self.assertRaises(SystemExit):
            Eyes(self.eyes.site, 'short')


if __name__ == '__main__':
    unittest.main()
