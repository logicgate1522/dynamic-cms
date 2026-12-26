"""Which parts of the application the AI can reach, checked against the real URL table.

Tools are matched to routes by the views they call, so the table cannot drift from the code. What is left out on
purpose needs a reason in mcp_project.json; anything else is reported as undecided, and the project's test fails.
"""
import inspect
import json
import re
from pathlib import Path

from django.conf import settings
from django.urls import get_resolver

from . import registry

OWN = ('oauth/', '.well-known/', 'mcp-admin/', 'api/mcp/')


def project_file():
    path = Path(getattr(settings, 'MCP_PROJECT_FILE', '') or Path(settings.BASE_DIR) / 'mcp_project.json')
    return json.loads(path.read_text()) if path.exists() else {}


def matches(route, pattern):
    """`*` stands for anything; every other character is literal (routes contain brackets)."""
    return re.fullmatch('.*'.join(map(re.escape, pattern.split('*'))), route) is not None


def _identity(view):
    return getattr(view, 'view_class', None) or getattr(view, 'cls', None) or inspect.unwrap(view)


def routes():
    """[(route, view)] for every URL except the ones this app adds."""
    out, own = [], (*OWN, *(u.lstrip('/') for u in (settings.MEDIA_URL, settings.STATIC_URL) if u and u.lstrip('/')))

    def walk(patterns, prefix):
        for p in patterns:
            route = prefix + str(p.pattern).lstrip('^')
            if hasattr(p, 'url_patterns'):
                walk(p.url_patterns, route)
            elif not route.startswith(own) and '<drf_format_suffix' not in route and '(?P<format>' not in route:
                out.append((route.rstrip('$'), _identity(p.callback)))
    walk(get_resolver().url_patterns, '')
    return out


def _calls(fn, views, seen):
    """The views a capability refers to, through its helpers and lookup tables in the same module."""
    if fn in seen:
        return set()
    seen.add(fn)
    names, stack = set(), [fn.__code__]
    while stack:
        code = stack.pop()
        names |= set(code.co_names)
        stack += [c for c in code.co_consts if inspect.iscode(c)]
    found = set()

    def look(value):
        if isinstance(value, (list, tuple, set)):
            for v in value:
                look(v)
        elif isinstance(value, dict):
            look(list(value.values()))
        elif inspect.ismodule(value):
            for name in names:
                item = getattr(value, name, None)
                if callable(item) and _identity(item) in views:
                    found.add(_identity(item))
        elif inspect.isfunction(value) and value.__module__ == fn.__module__:
            found.update(_calls(value, views, seen))
        elif callable(value) and _identity(value) in views:
            found.add(_identity(value))
    for name in names:
        look(fn.__globals__.get(name))
    return found


def matrix():
    """[{route, tools, reason}] in URL order. No tools and no reason means: undecided."""
    table, project = routes(), project_file()
    views, by_view = {v for _, v in table}, {}
    for c in registry.capabilities().values():
        for fn in filter(None, (c.run, c.preview)):
            for view in _calls(fn, views, set()):
                by_view.setdefault(view, set()).add(c.name)
    known, extra = registry.capabilities(), project.get('covered_by', {})
    rows = []
    for route, view in table:
        tools = by_view.get(view, set()) | {t for t in extra.get(route, []) if t in known}
        reason = '' if tools else next((r for pattern, r in project.get('not_exposed', {}).items() if matches(route, pattern)), '')
        rows.append({'route': route, 'tools': sorted(tools), 'reason': reason})
    return rows


def undecided():
    return [r['route'] for r in matrix() if not r['tools'] and not r['reason']]
