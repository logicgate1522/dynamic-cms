"""Looks at the pages of ONE website, for the site's own backend and nobody else.

It has no database and no secret but its own credential. A request names a path, a device and a block; the website's address comes from the
settings. Each look is a new process with a new browser that is ended when its time is up, one at a time: nothing is remembered between two.
"""
import hmac
import json
import logging
import os
import signal
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from rules import DEVICES, Refused, Site

log = logging.getLogger('eyes')
LOOK = [sys.executable, str(Path(__file__).with_name('look.py'))]
TASKS = ('view', 'read', 'check', 'words', 'preview')
MOST, MOST_WITH_DRAFTS = 8192, 600_000
STATUS = {'busy': 429, 'too_slow': 504, 'failed': 502, 'unreachable': 502}


def wanted(site, body):
    """A request reduced to the few things that may be asked."""
    if not isinstance(body, dict) or set(body) - {'task', 'path', 'device', 'block', 'part', 'words', 'drafts'}:
        raise Refused('bad_request', 'Unknown input.')
    job = {'task': body.get('task'), 'path': site.path(body.get('path')), 'device': body.get('device', 'phone'), 'block': body.get('block', ''), 'part': body.get('part', 0),
           'words': body.get('words', ''), 'drafts': body.get('drafts', {})}
    if job['task'] not in TASKS or job['device'] not in DEVICES:
        raise Refused('bad_request', 'Unknown task or device.')
    if not isinstance(job['block'], str) or len(job['block']) > 255 or not all(c.isalnum() or c in '-_' for c in job['block']):
        raise Refused('bad_request', 'A block is named with letters, digits, - and _.')
    if type(job['part']) is not int or not 0 <= job['part'] <= 60:
        raise Refused('bad_request', 'Unknown part.')
    if not isinstance(job['words'], str) or len(job['words']) > 300 or (job['task'] == 'words') != bool(job['words'].strip()):
        raise Refused('bad_request', 'Give the words to wait for, up to 300 characters.')
    drafts = job['drafts']
    if (job['task'] == 'preview') != bool(drafts) or not isinstance(drafts, dict) or set(drafts) - {'blocks', 'pages', 'sections'} or \
            not all(isinstance(v, list if k == 'sections' else dict) for k, v in drafts.items()):
        raise Refused('bad_request', 'Give the drafts to show, and only for a preview.')
    return job


class Eyes:
    def __init__(self, site, token, seconds=20.0):
        if len(token) < 32:
            raise SystemExit('EYES_SERVICE_TOKEN must be the same random value as in Django, at least 32 characters.')
        self.site, self.token, self.seconds, self.one = site, token, seconds, threading.Lock()

    def look(self, body):
        job = wanted(self.site, body)
        if not self.one.acquire(blocking=False):    # never a queue: the backend's workers must stay free to serve the page itself
            raise Refused('busy', 'The browser is looking at another page. Try again in a few seconds.')
        try:
            return self._run(job)
        finally:
            self.one.release()

    def _run(self, job):
        # The browser's process never gets this service's credential.
        env = {k: v for k, v in os.environ.items() if k != 'EYES_SERVICE_TOKEN'}
        child = subprocess.Popen(LOOK, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, start_new_session=True)
        try:
            out, err = child.communicate(json.dumps({**job, 'seconds': self.seconds}).encode(), timeout=self.seconds + 2)
        except subprocess.TimeoutExpired:
            end(child)
            child.communicate()
            raise Refused('too_slow', 'The page did not finish in time. The first look after a release is slow: look once more. If it happens again, the page may be stuck.') from None
        try:
            answer = json.loads(out)
        except ValueError:
            log.error('look failed: %s', err.decode('utf-8', 'replace')[-1500:])
            raise Refused('failed', 'The page could not be looked at.') from None
        if answer.get('refused'):
            raise Refused(*answer['refused'])
        return answer


def end(child):
    """The look and every process it started, also those the browser put into groups of their own."""
    family, rows = {child.pid}, subprocess.run(['ps', '-A', '-o', 'pid=,ppid='], capture_output=True, text=True).stdout.split('\n')
    pairs = [tuple(map(int, r.split())) for r in rows if len(r.split()) == 2]
    for _ in range(8):
        family |= {pid for pid, parent in pairs if parent in family}
    for pid in family:
        try:
            os.kill(pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass


def handler(eyes):
    class Handler(BaseHTTPRequestHandler):
        timeout = 40

        def log_message(self, *args):
            pass

        def answer(self, status, body):
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self.answer(200 if self.path == '/healthz' else 404, {'status': 'ok' if self.path == '/healthz' else 'not found'})

        def do_POST(self):
            if not hmac.compare_digest(self.headers.get('Authorization', '').encode(), f'Bearer {eyes.token}'.encode()):
                return self.answer(401, {'error': 'not allowed'})
            started, body = time.monotonic(), {}
            try:
                size = int(self.headers.get('Content-Length') or 0)
                if self.path != '/look' or not 0 < size <= MOST_WITH_DRAFTS:
                    raise Refused('bad_request', 'Unknown request.')
                try:
                    body = json.loads(self.rfile.read(size))
                except ValueError:
                    raise Refused('bad_request', 'Unknown request.') from None
                if size > MOST and not (isinstance(body, dict) and body.get('task') == 'preview'):
                    raise Refused('bad_request', 'Unknown request.')
                status, out = 200, eyes.look(body)
            except Refused as exc:
                status, out = STATUS.get(exc.code, 400), {'error': exc.code, 'message': exc.message}
            except Exception:
                log.exception('look failed')
                status, out = 502, {'error': 'failed', 'message': 'The page could not be looked at.'}
            log.info('look task=%s status=%s error=%s ms=%d', body.get('task') if isinstance(body, dict) and body.get('task') in TASKS else '-', status, out.get('error', ''), (time.monotonic() - started) * 1000)
            self.answer(status, out)
    return Handler


def main():
    logging.basicConfig(stream=sys.stdout, level='INFO', format='{"at":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","message":"%(message)s"}')
    e = os.environ
    eyes = Eyes(Site.from_env(), e.get('EYES_SERVICE_TOKEN', ''), min(25.0, float(e.get('EYES_SECONDS', '20'))))
    ThreadingHTTPServer((e.get('EYES_BIND', '127.0.0.1'), int(e.get('EYES_PORT', '8110'))), handler(eyes)).serve_forever()


if __name__ == '__main__':
    main()
