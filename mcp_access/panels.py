"""Panels: a tool's answer as a small page inside the chat (MCP Apps, 2026-01-26). Text apps get the same answer as before.

A capability names a function that turns its data into a view; the one page that draws every view is mcp_server/panel.html. A panel shows and asks, it never decides:
  - `ask` puts a sentence into the chat, as if the person had typed it;
  - `show` runs a reading tool again (a page further, one row in full). The gateway checks it like any other call;
  - `open` opens a page of this server, where a signed-in person approves. No other address is possible.
Text of customers is data here too: the page writes it as text, never as HTML.
"""
from typing import Any, Literal

from django.conf import settings
from pydantic import BaseModel, Field, model_validator

TONES = Literal['', 'good', 'wait', 'bad']


class Button(BaseModel):
    label: str = Field(max_length=60)
    ask: str = Field('', max_length=300)
    show: str = ''                       # the name of a reading tool
    arguments: dict[str, Any] = {}
    open: str = ''

    @model_validator(mode='after')
    def one_thing(self):
        if sum(map(bool, (self.ask, self.show, self.open))) != 1:
            raise ValueError('a button does exactly one of ask, show, open')
        if self.open and not self.open.startswith(settings.MCP_ISSUER_URL + '/'):
            raise ValueError('a button opens pages of this server only')
        return self


class Row(BaseModel):
    title: str
    text: str = ''
    side: str = ''       # an amount or a date, at the right
    badge: str = ''
    tone: TONES = ''
    buttons: list[Button] = []


class Figure(BaseModel):
    label: str
    value: str
    note: str = ''


class Part(BaseModel):
    heading: str = ''
    figures: list[Figure] = []
    rows: list[Row] = []
    empty: str = ''      # what to say when there are no rows


class View(BaseModel):
    title: str
    note: str = ''
    tone: TONES = ''
    parts: list[Part] = []
    buttons: list[Button] = []


def short(value, limit=300):
    if isinstance(value, dict) and 'pictures' in value:
        return f'{len(value["pictures"])} pictures (see them on the approval page)'
    text = '' if value is None else value if isinstance(value, str) else ', '.join(map(str, value)) if isinstance(value, list) and not any(isinstance(v, (dict, list)) for v in value) else str(value)
    return text if len(text) <= limit else text[:limit - 1] + '…'


def approval(summary, changes, warnings, info):
    """The card of one action that waits for a person. The link is the only way on."""
    waits = info['status'] == 'pending'
    words = {'pending': ('Waiting for your approval', 'wait'), 'approved': ('Approved, not run yet', 'good'), 'done': ('Done', 'good'), 'rejected': ('Rejected', 'bad'),
             'failed': ('Failed', 'bad'), 'stale': ('Out of date: ask again', 'bad'), 'expired': ('Expired: ask again', 'bad'), 'running': ('Running', 'wait')}
    note, tone = words.get(info['status'], (info['status'], ''))
    return View(title=summary, note=note, tone=tone, buttons=[
        Button(label='Look and decide', open=info['url'])] if waits else [Button(label='Run it now', ask=f'I approved "{summary[:150]}". Run it now.')] if info['status'] == 'approved' else [], parts=[
        *([Part(heading='What changes', rows=[Row(title=str(c['field']), text=f'{short(c.get("before")) or "(empty)"} → {short(c.get("after")) or "(empty)"}') for c in changes[:12]])] if changes else []),
        *([Part(heading='Please check', rows=[Row(title=short(w)) for w in warnings])] if warnings else [])])


def of(cap, result):
    """The view of one answer as plain data, or None. A panel that cannot be drawn never spoils the answer."""
    if not settings.MCP_PANELS or result['status'] == 'error':
        return None
    try:
        if result['status'] == 'approval_required':
            view = approval(result['data']['summary'], result['changes'], result['warnings'], result['approval'])
        elif cap.panel:
            view = cap.panel(result['data'])
        else:
            return None
        return view.model_dump(exclude_defaults=True)
    except Exception:
        import logging
        logging.getLogger('mcp').exception('mcp panel of %s could not be made', cap.name)
        return None
