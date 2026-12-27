"""End to end, over real HTTP: a real Django, a real MCP server, a real sign-in and a real MCP client.

    <mcp python> mcp_server/tests/e2e.py --django-python <venv>/bin/python [--manage path/to/manage.py]

Uses its own throwaway database and port numbers. Takes well under a minute.
"""
import argparse
import asyncio
import base64
import hashlib
import html
import json
import os
import re
import secrets
import struct
import subprocess
import sys
import tempfile
import time
import zlib
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx
from fastmcp import Client
from fastmcp.client.auth import BearerAuth

ROOT = Path(__file__).resolve().parents[2]
ap = argparse.ArgumentParser()
ap.add_argument('--django-python', default=str(ROOT / 'venv/bin/python'))
ap.add_argument('--manage', default=str(ROOT / 'manage.py'))
ap.add_argument('--cms', default='', help='where the CMS API is mounted, e.g. /cms/api (default: read from the project)')
ap.add_argument('--port', type=int, default=8471, help='this and the next port are used')
opt = ap.parse_args()
DJ, MC = f'http://localhost:{opt.port}', f'http://localhost:{opt.port + 1}'
RESOURCE, CALLBACK = MC + '/mcp', 'http://localhost:9999/callback'
PASSWORD = secrets.token_urlsafe(16)
passed, failed = 0, []


def check(name, ok, detail=''):
    global passed
    if ok:
        passed += 1
        print(f'PASS  {name}')
    else:
        failed.append(name)
        print(f'FAIL  {name}  {str(detail)[:600]}')



def mounted_at():
    """Where this project serves the CMS API (/api, /cms/api, …), read from its own addresses."""
    code = "from mcp_access.coverage import routes; print('MOUNT=/' + next(r for r, *_ in routes() if r.endswith('api/images/')).removesuffix('/images/'))"
    out = subprocess.run([*dj, 'shell', '-c', code], capture_output=True, text=True, **run)
    return re.search(r'MOUNT=(\S+)', out.stdout)[1]


SEED = '''
from django.contrib.auth import get_user_model
from oauth2_provider.models import Application
from django.core.management import call_command
from django.conf import settings
if "DatabaseCache" in settings.CACHES["default"]["BACKEND"]: call_command("createcachetable")
U = get_user_model()
for name, staff in (("boss", True), ("customer", False)):
    u = U.objects.create_user(username=name, email=name + "@example.com", password={pw!r}); u.is_staff = staff; u.save()
try:
    from accounts.models import StaffProfile
    StaffProfile.objects.create(user=U.objects.get(username="boss"), role="Owner")
except ImportError: pass
Application.objects.create(client_id="e2e", name="E2E client", client_type="public", authorization_grant_type="authorization-code", redirect_uris={cb!r})
from api.models import ComponentData, PageSEO
ComponentData.objects.create(name="e2e-hero", data={{"heading": "Old heading", "cta": {{"label": "Buy", "href": "/shop"}}}})
ComponentData.objects.create(name="e2e-other", data={{"text": "a"}}, draft_data={{"text": "someone else's draft"}}, status="draft")
PageSEO.objects.create(path="e2e-page", data={{"title": "E2E page"}})
'''


def sign_in(web, user):
    page = web.get(DJ + '/mcp-admin/login/')
    csrf = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', page.text)[1]
    return web.post(DJ + '/mcp-admin/login/', data={'username': user, 'password': PASSWORD, 'csrfmiddlewaretoken': csrf, 'next': '/mcp-admin/'}, headers={'Referer': DJ + '/'})


def connect(web, scopes, resource=RESOURCE, keep=None):
    """The authorization-code flow a client runs. Returns the token response."""
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
    q = {'response_type': 'code', 'client_id': 'e2e', 'redirect_uri': CALLBACK, 'state': 'xyz', **({'scope': ' '.join(scopes)} if scopes else {}),
         'code_challenge': challenge, 'code_challenge_method': 'S256', **({'resource': resource} if resource else {})}
    page = web.get(DJ + '/oauth/authorize/?' + urlencode(q))
    if page.status_code != 200:
        return page
    form = [(k, html.unescape(v)) for k, v in re.findall(r'<input type="hidden" name="([^"]+)" value="([^"]*)"', page.text)]
    ticked = re.findall(r'name="scope" value="([^"]+)" checked', page.text)
    form += [('scope', s) for s in ticked if keep is None or s in keep] + [('allow', 'True')]
    back = web.post(DJ + '/oauth/authorize/', content=urlencode(form), headers={'Content-Type': 'application/x-www-form-urlencoded', 'Referer': DJ + '/'})
    code = parse_qs(urlsplit(back.headers.get('location', '')).query).get('code')
    if not code:
        return back
    return httpx.post(DJ + '/oauth/token/', data={'grant_type': 'authorization_code', 'code': code[0], 'redirect_uri': CALLBACK, 'client_id': 'e2e', 'code_verifier': verifier, **({'resource': resource} if resource else {})})


def picture(shade):
    line = b'\0' + bytes((20, shade, 80)) * 64
    part = lambda kind, data: struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))  # noqa: E731
    return b'\x89PNG\r\n\x1a\n' + part(b'IHDR', struct.pack('>IIBBBBB', 64, 64, 8, 2, 0, 0, 0)) + part(b'IDAT', zlib.compress(line * 64)) + part(b'IEND', b'')


async def call(token, tool, args=None):
    async with Client(RESOURCE, auth=BearerAuth(token)) as c:
        r = await c.call_tool(tool, args or {}, raise_on_error=False)
        return r.structured_content if r.structured_content is not None else {'status': 'error', 'raw': str(r.content)}


async def tools(token):
    async with Client(RESOURCE, auth=BearerAuth(token)) as c:
        return {t.name: t for t in await c.list_tools()}


async def scenarios():
    web = httpx.Client(follow_redirects=False)
    anon = httpx.post(RESOURCE, json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'}, headers={'Accept': 'application/json, text/event-stream'})
    check('no token: 401 that points to the sign-in details', anon.status_code == 401 and 'resource_metadata' in anon.headers.get('www-authenticate', ''), anon.headers)
    prm = httpx.get(MC + '/.well-known/oauth-protected-resource/mcp').json()
    check('protected-resource metadata names this address and Django', prm['resource'] == RESOURCE and prm['authorization_servers'][0].rstrip('/') == DJ, prm)
    meta = httpx.get(DJ + '/.well-known/oauth-authorization-server').json()
    check('server metadata: S256 only, public clients, client documents, no open registration', meta['code_challenge_methods_supported'] == ['S256'] and 'none' in meta['token_endpoint_auth_methods_supported']
          and meta['client_id_metadata_document_supported'] is True and 'registration_endpoint' not in meta and meta['response_types_supported'] == ['code'], meta)
    check('the client-management pages of the OAuth library are not mounted', all(httpx.get(DJ + p).status_code == 404 for p in ('/oauth/applications/', '/oauth/applications/register/', '/applications/')))
    evil = httpx.post(RESOURCE, json={}, headers={'Host': 'evil.example', 'Accept': 'application/json'})
    check('a foreign Host header is refused', evil.status_code in (400, 403, 421), evil.status_code)

    check('a customer cannot sign in here', sign_in(httpx.Client(), 'customer').status_code == 200)
    check('staff can sign in', sign_in(web, 'boss').status_code == 302)
    everything = ['cms:read', 'cms:write', 'cms:publish', 'seo:read', 'seo:write', 'media:read', 'media:manage']
    check('a request for another address is refused', connect(web, everything, 'https://other.example/mcp').status_code == 400)
    check('a request without an address is refused', connect(web, everything, None).status_code == 400)
    grant = connect(web, everything)
    check('sign-in, consent and code exchange', grant.status_code == 200, grant.text)
    tok = grant.json()['access_token']

    listed = await tools(tok)
    check('tools are discovered with schemas and hints', {'get_site_info', 'list_pages', 'get_content', 'update_content_draft', 'publish_content'} <= set(listed)
          and listed['get_content'].annotations.read_only_hint is True and 'name' in listed['get_content'].input_schema['properties'], list(listed))
    info = await call(tok, 'get_site_info')
    check('get_site_info', info['status'] == 'completed' and info['data']['signed_in_as'] == 'boss', info)
    pages = await call(tok, 'list_pages', {'search': 'e2e'})
    check('list_pages', any(p['path'] == '/e2e-page' for p in pages['data']['pages']), pages)

    public = DJ + (opt.cms or mounted_at()) + '/home/e2e-hero/'
    draft = await call(tok, 'update_content_draft', {'name': 'e2e-hero', 'changes': {'heading': 'New heading'}})
    check('a draft is saved with before and after', draft['status'] == 'completed' and draft['changes'] == [{'field': 'heading', 'before': 'Old heading', 'after': 'New heading'}], draft)
    check('visitors still see the old text', httpx.get(public).json()['heading'] == 'Old heading')
    check('untouched nested fields survive', draft['data']['draft']['cta'] == {'label': 'Buy', 'href': '/shop'}, draft)
    bad = await call(tok, 'update_content_draft', {'name': 'e2e-hero', 'changes': {'headline': 'typo'}})
    check('a wrong field name is refused, with the right names', bad['error']['code'] == 'invalid_input' and 'heading' in bad['error']['message'], bad)
    extra = await call(tok, 'get_content', {'name': 'e2e-hero', 'user_id': 1})
    check('unknown input is refused', extra['error']['code'] == 'invalid_input', extra)
    stale = await call(tok, 'publish_content', {'name': 'e2e-hero', 'draft_version': '0' * 64})
    check('publishing a text nobody saw is refused', stale['error']['code'] == 'conflict', stale)
    pub = await call(tok, 'publish_content', {'name': 'e2e-hero', 'draft_version': draft['data']['draft_version']})
    check('publish goes live', pub['status'] == 'completed' and httpx.get(public).json()['heading'] == 'New heading', pub)
    check("someone else's draft was not published", httpx.get(public.replace('e2e-hero', 'e2e-other')).json() == {'text': 'a'})
    history = await call(tok, 'get_content_history', {'name': 'e2e-hero'})
    check('the change is in the history', any(h.get('note') == 'publish' for h in history['data']), history)

    asked = await call(tok, 'create_redirect', {'source': '/e2e-old', 'destination': '/e2e-page'})
    aid, link = asked['approval']['id'], asked['approval']['url']
    early = await call(tok, 'apply_approved_action', {'approval_id': aid})
    async with Client(RESOURCE, auth=BearerAuth(tok)) as c:
        ui = (listed['create_redirect'].meta or {}).get('ui', {})
        card = await c.call_tool('get_approval_request', {'approval_id': aid})
        page = await c.read_resource(ui.get('resourceUri', 'ui://none'))
    view = (card.meta or {}).get('view') or {}
    check('a panel comes with the action: a page without any address of its own, and the only button opens the approval page', page[0].mime_type == 'text/html;profile=mcp-app' and 'src=' not in page[0].text
          and [b.get('open') for b in view.get('buttons', [])] == [link] and 'view' not in card.structured_content, (ui, view))
    check('a panel may call reading tools only', ui.get('visibility') == ['model'] and all((t.meta or {}).get('ui', {}).get('visibility') == ['model'] for t in listed.values() if not t.annotations.read_only_hint))
    check('a sensitive action waits for a person', asked['status'] == 'approval_required' and early['error']['code'] == 'requires_approval', (asked, early))
    csrf = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', web.get(link).text)[1]
    web.post(link, data={'decision': 'approve', 'csrfmiddlewaretoken': csrf}, headers={'Referer': DJ + '/'})
    done, twice = await call(tok, 'apply_approved_action', {'approval_id': aid}), await call(tok, 'apply_approved_action', {'approval_id': aid})
    found = await call(tok, 'list_redirects', {'search': 'e2e-old'})
    check('after approval in the browser it runs, once', done['status'] == twice['status'] == 'completed' and len(found['data']['redirects']) == 1, (done, twice, found))

    chat = listed.get('save_chat_image')
    check('ChatGPT is told which field takes a picture', chat is not None and (chat.meta or {}).get('openai/fileParams') == ['image'] and chat.input_schema['properties']['image'].get('type') == 'object', chat)
    up = await call(tok, 'create_image_upload_link', {'alt_text': 'A green square', 'images': 2})
    sent = httpx.post(up['data']['upload_url'], files=[('image', (f'{n}.png', picture(n), 'image/png')) for n in (60, 200)])
    async with Client(RESOURCE, auth=BearerAuth(tok)) as c:
        seen = await c.call_tool('view_image', {'image_id': sent.json()['images'][0]['id']}, raise_on_error=False)
    check('pictures go in through one link and the model sees them', sent.status_code == 201 and [c.type for c in seen.content] == ['text', 'image'] and seen.structured_content is None
          and listed['view_image'].output_schema is None and 'image' not in json.loads(seen.content[0].text) and json.loads(seen.content[0].text)['data']['width'], (sent.text, seen))

    hello = httpx.post(RESOURCE, json={'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2025-06-18', 'capabilities': {}, 'clientInfo': {'name': 'e2e', 'version': '1'}}},
                       headers={'Accept': 'application/json, text/event-stream', 'Authorization': f'Bearer {tok}'}).json()['result']['capabilities']
    check('no promise to announce new tools, which this service cannot keep', not hello['tools'].get('listChanged'), hello)

    plan = await call(tok, 'plan_job', {'job': 'change_search_texts', 'options': {'changes': [{'path': '/e2e-page', 'title': 'Title from a long job'}]}})
    early = await call(tok, 'start_job', {'job_id': plan['data']['job_id']})
    check('a long job is planned, and without a worker it says so instead of waiting forever', plan['changes'][0]['after'] == 'Title from a long job' and early['error']['code'] == 'external_service_unavailable', (plan, early))
    worker = start_worker()
    try:
        for _ in range(60):
            begun = await call(tok, 'start_job', {'job_id': plan['data']['job_id']})
            if begun['status'] == 'completed':
                break
            await asyncio.sleep(.5)
        for _ in range(60):
            job = await call(tok, 'get_job', {'job_id': plan['data']['job_id']})
            if job['data']['status'] not in ('running', 'waiting'):
                break
            await asyncio.sleep(.5)
        after = await call(tok, 'get_page_seo', {'path': '/e2e-page'})
        check('the worker does it, on its own', job['data']['status'] == 'done' and after['data']['saved']['seoTitle'] == 'Title from a long job', (begun, job, after))
    finally:
        worker.terminate()
        check('and it stops in peace when told to', worker.wait(20) == 0, worker.returncode)

    few = connect(web, [], keep=['cms:read']).json()['access_token']
    names = await tools(few)
    check('unticked permissions: the tools are not offered', 'get_content' in names and 'update_content_draft' not in names, list(names))
    denied = await call(few, 'update_content_draft', {'name': 'e2e-hero', 'changes': {'heading': 'x'}})
    check('… and calling one anyway does nothing', denied['status'] == 'error' and httpx.get(public).json()['heading'] == 'New heading', denied)

    svc = {'Authorization': f'Bearer {SERVICE}'}
    api = DJ + '/api/mcp/v1/'
    check('the gateway refuses callers without the service credential', httpx.post(api + 'introspect/', json={'token': tok}).status_code == 401)
    alone = httpx.post(api + 'tools/get_site_info/', json={'arguments': {}, 'assertion': 'x'}, headers=svc).json()
    check('the service credential alone can run nothing', alone['error']['code'] == 'authentication_required', alone)
    one = httpx.post(api + 'delegate/', json={'token': tok, 'tool': 'get_content', 'arguments': {'name': 'e2e-hero'}}, headers=svc).json()['assertion']
    swap = httpx.post(api + 'tools/get_content/', json={'arguments': {'name': 'e2e-other'}, 'assertion': one}, headers=svc).json()
    other = httpx.post(api + 'tools/get_content_history/', json={'arguments': {'name': 'e2e-hero'}, 'assertion': one}, headers=svc).json()
    first = httpx.post(api + 'tools/get_content/', json={'arguments': {'name': 'e2e-hero'}, 'assertion': one}, headers=svc).json()
    again = httpx.post(api + 'tools/get_content/', json={'arguments': {'name': 'e2e-hero'}, 'assertion': one}, headers=svc).json()
    check('a delegation fits one tool and one set of arguments, once', (swap['status'], other['status'], first['status'], again['status']) == ('error', 'error', 'completed', 'error'), (swap, other, first, again))

    refreshed = httpx.post(DJ + '/oauth/token/', data={'grant_type': 'refresh_token', 'refresh_token': grant.json()['refresh_token'], 'client_id': 'e2e'})
    check('the connection renews itself and stays bound to this address', refreshed.status_code == 200 and (await call(refreshed.json()['access_token'], 'get_site_info'))['status'] == 'completed', refreshed.text)
    tok = refreshed.json()['access_token']
    csrf = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', web.get(DJ + '/mcp-admin/').text)[1]
    web.post(DJ + '/mcp-admin/', data={'action': 'disconnect-me', 'csrfmiddlewaretoken': csrf}, headers={'Referer': DJ + '/'})
    r = httpx.post(RESOURCE, json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'}, headers={'Accept': 'application/json, text/event-stream', 'Authorization': f'Bearer {tok}'})
    dead = httpx.post(DJ + '/oauth/token/', data={'grant_type': 'refresh_token', 'refresh_token': refreshed.json()['refresh_token'], 'client_id': 'e2e'})
    check('disconnecting ends access at once', r.status_code == 401 and dead.status_code == 400, (r.status_code, dead.status_code))


def wait(url):
    for _ in range(120):
        try:
            httpx.get(url, timeout=2)
            return
        except httpx.HTTPError:
            time.sleep(.25)
    raise SystemExit(f'{url} did not start')


def start_worker():
    return subprocess.Popen([*dj, 'mcp_worker'], stdout=logs, stderr=logs, **run)


SERVICE = secrets.token_urlsafe(40)
with tempfile.TemporaryDirectory() as tmp:
    manage = Path(opt.manage).resolve()
    env = {**os.environ, 'SECRET_KEY': 'e2e-' + secrets.token_hex(20), 'DEBUG': 'True', 'DJANGO_DEBUG': '1', 'MCP_ENABLED': '1', 'MCP_PANELS': '1', 'MCP_ISSUER_URL': DJ, 'MCP_PUBLIC_URL': RESOURCE,
           'MCP_SERVICE_TOKEN': SERVICE, 'DJANGO_INTERNAL_URL': DJ, 'MCP_PORT': str(opt.port + 1), 'PYTHONPATH': tmp, 'STRIPE_SECRET_KEY': '', 'RESEND_API_KEY': ''}
    module = re.search(r"DJANGO_SETTINGS_MODULE['\"], ['\"]([\w.]+)", manage.read_text())[1]
    # The project's own settings, on a database of its own: the developer's data is never touched.
    (Path(tmp) / 'e2e_settings.py').write_text(f"from {module} import *\nDATABASES = {{'default': {{'ENGINE': 'django.db.backends.sqlite3', 'NAME': {str(Path(tmp) / 'e2e.sqlite3')!r}, 'OPTIONS': {{'timeout': 20}}}}}}\n")
    dj = [opt.django_python, str(manage)]
    env['DJANGO_SETTINGS_MODULE'] = 'e2e_settings'
    run = dict(cwd=manage.parent, env=env)
    logs = open(Path(tmp) / 'log', 'w+')
    # The MCP service needs no database, so it starts while Django prepares its own.
    mcp = subprocess.Popen([sys.executable, str(ROOT / 'mcp_server/server.py')], stdout=logs, stderr=logs, env={k: v for k, v in env.items() if k != 'PYTHONPATH'})
    try:
        subprocess.run([*dj, 'migrate', '-v0', '--skip-checks'], check=True, **run)
        subprocess.run([*dj, 'shell', '-c', SEED.format(pw=PASSWORD, cb=CALLBACK)], check=True, stdout=subprocess.DEVNULL, **run)
    except BaseException:
        mcp.terminate()
        raise
    procs = [subprocess.Popen([*dj, 'runserver', str(opt.port), '--noreload', '--skip-checks'], stdout=logs, stderr=logs, **run), mcp]
    try:
        wait(DJ + '/mcp-admin/login/'); wait(MC + '/healthz')
        table = subprocess.run([*dj, 'mcp', 'coverage'], capture_output=True, text=True, **run)
        check('every part of the application has a tool or a stated reason (mcp coverage)', table.returncode == 0 and ' 0 undecided.' in table.stdout, table.stdout[-300:] + table.stderr[-300:])
        check('the MCP service reaches Django', httpx.get(MC + '/readyz').status_code == 200)
        asyncio.run(scenarios())
    except Exception as exc:
        import traceback; traceback.print_exc()
        failed.append(f'stopped early: {exc}')
    finally:
        for p in procs:
            p.terminate(); p.wait(10)
        logs.seek(0); text = logs.read()
        leaked = [w for w in (SERVICE, PASSWORD) if w in text]
        check('no secret appears in the logs', not leaked)
        if failed:
            print('\n--- server log (end) ---\n' + text[-5000:])
print(f'\n{passed} passed, {len(failed)} failed')
sys.exit(1 if failed else 0)
