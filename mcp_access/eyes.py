"""The line to the browser service (site_eyes/). It gets a path, a device and a block name, and decides itself what may be opened."""
import json
import logging
import urllib.error
import urllib.request

from django.conf import settings

from .results import ToolError

log = logging.getLogger('mcp')
OFF = 'Looking at pages is not set up on this website. Ask the person who runs it (MCP_GUIDE.md, "Eyes"). Until then ask the user what they see.'
CODES = {'busy': 'rate_limited', 'bad_request': 'invalid_input', 'bad_path': 'invalid_input', 'closed': 'permission_denied', 'no_block': 'not_found', 'leads_away': 'conflict', 'redirect_loop': 'conflict'}


def is_on():
    return bool(settings.MCP_EYES_URL)


def look(task, path, **more):
    """One look at one page. Never repeated by itself."""
    if not is_on():
        raise ToolError('external_service_unavailable', OFF)
    ask = urllib.request.Request(settings.MCP_EYES_URL + '/look', json.dumps({'task': task, 'path': path, **more}).encode(),
                                 {'Content-Type': 'application/json', 'Authorization': f'Bearer {settings.MCP_EYES_TOKEN}'})
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(ask, timeout=26) as answer:
            return json.loads(answer.read())
    except urllib.error.HTTPError as exc:
        try:
            said = json.loads(exc.read())
        except ValueError:
            said = {}
        if exc.code == 401:
            log.error('mcp eyes refused our credential: MCP_EYES_TOKEN and EYES_SERVICE_TOKEN differ')
        raise ToolError(CODES.get(said.get('error'), 'external_service_unavailable'), said.get('message') or 'The browser could not look at this page.') from None
    except (OSError, ValueError):
        raise ToolError('external_service_unavailable', 'The browser that looks at pages does not answer. Nothing else is affected; try again shortly.') from None


def first_words(value):
    """The first real text in a changed value: what to look for on the page afterwards."""
    if isinstance(value, str):
        text = ' '.join(value.split())
        return text[:120] if len(text) >= 3 and any(c.isalpha() for c in text) and not text.startswith(('/', 'http', '#')) else ''
    for inner in value.values() if isinstance(value, dict) else value if isinstance(value, list) else ():
        if found := first_words(inner):
            return found
    return ''


def _new_text(before, after):
    """The first text that is new: in a list only what differs from the same place before."""
    if isinstance(after, list):
        old = before if isinstance(before, list) else []
        return next((w for n, item in enumerate(after) if (w := _new_text(old[n] if n < len(old) else None, item))), '')
    if isinstance(after, dict):
        old = before if isinstance(before, dict) else {}
        return next((w for k, item in after.items() if (w := _new_text(old.get(k), item))), '')
    return '' if before == after else first_words(after)


def next_step(ctx, path, changes=(), words=''):
    """For the answer of a tool that changed the live website: the call that looks whether visitors see it. Nothing when that is not possible."""
    words = words or next((w for c in changes if (w := _new_text(c.before, c.after))), '')
    if not (is_on() and path and 'cms:read' in ctx.scopes):
        return {}
    ask = {'tool': 'wait_for_words', 'arguments': {'path': path, 'words': words}} if words else {'tool': 'view_page', 'arguments': {'path': path}}
    return {'next': {**ask, 'why': 'Look at the real page, then tell the user what visitors see now.'}}
