"""What can be done with something right now, for a tool that shows it: `{'order': …, 'actions': possible(ctx, Action(...), …)}`.

`why_not` must come from the SAME function the view or tool itself refuses with, never from a second copy of the rule. The tests hold every
answer against the real tools with `check_actions` (tests/base.py)."""
from typing import Any

from pydantic import BaseModel

from . import registry
from .models import McpControl


class Action(BaseModel):
    """`arguments` can be sent as they are; `needs` must still come from the user or another tool; `choices` lists the values allowed for a field."""
    tool: str
    why_not: str = ''
    arguments: dict[str, Any] = {}
    needs: list[str] = []
    choices: dict[str, list[Any]] = {}
    note: str = ''


def possible(ctx, *actions):
    """The actions as the assistant reads them. What this connection may not use is closed too, whatever the state."""
    off, out = set(McpControl.load().disabled_tools), []
    for a in actions:
        cap = registry.capabilities().get(a.tool)
        unknown = {*a.arguments, *a.needs, *a.choices} - set(cap.args.model_fields) if cap else {a.tool}
        if unknown:
            raise registry.RegistryError(f'An action names something that does not exist: {a.tool} {sorted(unknown)}.')
        why = a.why_not
        if cap.name in off:
            why = 'Switched off by staff.'
        elif cap.scope not in ctx.scopes:
            why = f'This connection was not given the permission "{cap.scope}".'
        row = {'tool': a.tool, 'possible': not why}
        if why:
            row['why_not'] = why
        else:
            row |= {k: v for k, v in (('arguments', a.arguments), ('needs', a.needs), ('choices', a.choices), ('note', a.note)) if v}
            if cap.risk == registry.SENSITIVE:
                row['approval'] = True
        out.append(row)
    return out
