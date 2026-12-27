"""The one path every tool call takes:

  delegation -> kill switch -> scope -> input -> rate limit -> (once) -> the existing view, which checks the role

A sensitive capability stops after its preview and waits. `apply` later runs the STORED arguments, once, and only if
what the person saw is still true.
"""
import json
import logging
import time
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.dispatch import Signal
from django.urls import reverse
from django.utils import timezone
from django.utils.module_loading import import_string
from pydantic import ValidationError

from . import panels, registry, tokens
from .context import Context, plain
from .models import McpApproval, McpCall, McpControl, McpOnce
from .results import ApprovalInfo, ErrorInfo, Outcome, Result, ToolError

log = logging.getLogger('mcp')
# Sent after every call: capability, call. A project can copy it into its own audit trail. A failing receiver changes nothing.
tool_called = Signal()

MAX_RESULT = 250_000
SECRET_WORDS = ('password', 'secret', 'token', 'apikey', 'api_key', 'credential', 'authorization', 'private_key', 'download_url')


def redact(value):
    if isinstance(value, dict):
        return {k: '[hidden]' if any(w in str(k).lower() for w in SECRET_WORDS) else redact(v) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v) for v in value]
    return value[:500] + '…' if isinstance(value, str) and len(value) > 500 else value


def open_scopes():
    """The permissions that open anything at all here: at least one of their tools is not closed by staff."""
    control = McpControl.load()
    return {c.scope for c in registry.capabilities().values() if control.allows(c.name)}


def allowed(scopes):
    """The capabilities this connection may see."""
    control = McpControl.load()
    return [c for c in registry.capabilities().values() if c.scope in scopes and control.allows(c.name)]


def _limit(user, kind, per_minute):
    key = f'mcp:{kind}:{user.pk}:{int(time.time() // 60)}'
    cache.add(key, 0, 120)
    try:
        count = cache.incr(key)
    except ValueError:
        count = 1
    if count > per_minute:
        raise ToolError('rate_limited', 'Too many requests. Wait a minute, then continue.')


def _outcome(value):
    return value if isinstance(value, Outcome) else Outcome(data=value)


def _parse(cap, arguments):
    try:
        return cap.args.model_validate(arguments)
    except ValidationError as exc:
        fields = {'.'.join(str(p) for p in e['loc']) or 'input': e['msg'] for e in exc.errors()}
        raise ToolError('invalid_input', 'Check the input: ' + '; '.join(f'{k}: {v}' for k, v in fields.items()), fields) from None


def invoke(tool, arguments, assertion):
    """A call that came through the MCP service."""
    def who():
        request_id, token = tokens.accept_delegation(assertion, tool, arguments)
        return request_id, tokens.caller(token)
    out = _answer(tool, arguments, who)
    view = panels.of(registry.capabilities().get(tool), out)
    return {**out, 'view': view} if view else out


def invoke_for(caller, tool, arguments, request_id):
    """A step of a long job (jobs.py). `caller` comes from tokens.still_connected, asked again for every step. A request id is good for one call, ever."""
    return _answer(tool, arguments, lambda: (request_id, caller))


def _answer(tool, arguments, who):
    """Returns a Result as plain JSON. Never raises for something the AI or user can act on."""
    started = time.monotonic()
    cap, call = None, None
    try:
        request_id, caller = who()
        cap = registry.capabilities().get(tool)
        try:
            with transaction.atomic():
                call = McpCall.objects.create(
                    request_id=request_id, user=caller.user, client_name=caller.client_name, tool=tool[:80],
                    risk=cap.risk if cap else 'unknown',
                    # What was read is not worth storing, and a search can hold personal details. What was changed is.
                    arguments=redact(arguments) if cap and cap.risk != registry.READ else {'fields': sorted(arguments)})
        except IntegrityError:
            raise ToolError('conflict', 'This request was already used.') from None
        result = _run(cap, tool, arguments, caller, call)
    except ToolError as exc:
        result = Result(status='error', tool=tool, error=exc.info(), resource=exc.resource)
    except Exception:
        log.exception('mcp tool failed tool=%s', tool)
        result = Result(status='error', tool=tool, error=ErrorInfo(
            code='internal_error', message='Something went wrong. Check the current state before trying again.'))
    if call is not None:
        result.request_id = str(call.request_id)
        call.status, call.error_code = result.status, result.error.code if result.error else ''
        call.resource, call.duration_ms = result.resource[:200], int((time.monotonic() - started) * 1000)
        call.save(update_fields=['status', 'error_code', 'resource', 'duration_ms', 'approval'])
        tool_called.send_robust(sender=McpCall, capability=cap, call=call)
    log.info('mcp tool=%s user=%s status=%s error=%s ms=%s request=%s', tool, call.user_id if call else None, result.status,
             result.error.code if result.error else '', call.duration_ms if call else 0, result.request_id)
    out = plain(result.model_dump())
    if len(json.dumps(out)) > MAX_RESULT:
        out.update(status='error' if cap.risk == registry.READ else out['status'], data=None)
        if cap.risk == registry.READ:
            out['error'] = {'code': 'too_large', 'message': 'The answer is too large. Use a filter, a smaller page, or ask for one item.', 'fields': None}
        else:
            out['warnings'].append('The change was made, but its details are too large to show.')
    elif result._image:
        out['image'] = result._image
    return out


def _run(cap, tool, arguments, caller, call):
    if cap is None or not McpControl.load().allows(cap.name):
        raise ToolError('not_found', f'There is no tool called {tool}.')
    if cap.scope not in caller.scopes:
        raise ToolError('permission_denied', f'This connection was not given the permission "{cap.scope}". Reconnect and tick it.')
    args = _parse(cap, arguments)
    _limit(caller.user, 'call', settings.MCP_CALLS_PER_MINUTE)
    if cap.risk != registry.READ:
        _limit(caller.user, 'write', settings.MCP_WRITES_PER_MINUTE)
    ctx = Context(caller.user, client_name=call.client_name)
    ctx.scopes, ctx.record, ctx.caller = set(caller.scopes), call, caller
    if cap.risk == registry.SENSITIVE:
        return _ask(cap, args, ctx, call)
    if cap.once:
        return _run_once(cap, args, arguments, ctx)
    return _finish(cap, _outcome(cap.run(ctx, args)))


def _finish(cap, outcome):
    result = Result(status='completed', tool=cap.name, untrusted_content=cap.untrusted, **outcome.model_dump(exclude={'image'}))
    result._image = outcome.image
    if outcome.image:
        result.picture = registry.UNSEEN
    return result


def _run_once(cap, args, arguments, ctx):
    arguments_hash = tokens.digest({k: v for k, v in arguments.items() if k != 'idempotency_key'})
    try:
        with transaction.atomic():
            row = McpOnce.objects.create(user=ctx.user, tool=cap.name, key=args.idempotency_key, arguments_hash=arguments_hash)
    except IntegrityError:
        row = McpOnce.objects.get(user=ctx.user, tool=cap.name, key=args.idempotency_key)
        if row.arguments_hash != arguments_hash:
            raise ToolError('conflict', 'This idempotency_key was already used for a different request.') from None
        if row.result is None:
            raise ToolError('conflict', 'An earlier attempt did not report back. Check whether it worked before using a new key.') from None
        result = Result.model_validate(row.result)
        result.warnings = [*result.warnings, 'This had already been done. Nothing was repeated.']
        return result
    try:
        result = _finish(cap, _outcome(cap.run(ctx, args)))
    except ToolError as exc:
        if exc.code not in ('internal_error', 'external_service_unavailable'):
            row.delete()  # refused before anything happened: the same key may be corrected and sent again
        raise
    row.result = plain(result.model_dump())
    row.save(update_fields=['result'])
    return result


# ---------------------------------------------------------------- approvals

def approval_info(row):
    return ApprovalInfo(id=str(row.pk), url=settings.MCP_ISSUER_URL + reverse('mcp-approval', args=[row.pk]),
                        expires_at=row.expires_at.isoformat(), status=current_status(row))


def current_status(row):
    waiting = row.status in (row.Status.PENDING, row.Status.APPROVED)
    return 'expired' if waiting and row.expires_at <= timezone.now() else row.status


def _ask(cap, args, ctx, call):
    preview = cap.preview(ctx, args)
    row = McpApproval.objects.create(
        # Only what was really sent: a field left out must not come back as null, which would mean "clear it".
        tool=cap.name, arguments=args.model_dump(mode='json', exclude_unset=True), state_hash=tokens.digest(plain(preview.state)),
        summary=preview.summary, changes=plain([c.model_dump() for c in preview.changes]), warnings=preview.warnings,
        user=ctx.user, client_name=ctx.client_name, expires_at=timezone.now() + timedelta(minutes=settings.MCP_APPROVAL_MINUTES))
    call.approval = row
    return Result(status='approval_required', tool=cap.name, data={'summary': preview.summary}, changes=preview.changes,
                  warnings=preview.warnings, approval=approval_info(row))


def may_decide(user, row):
    """Who may approve: by default the person whose assistant asked, or a superuser. MCP_APPROVER narrows it."""
    if not (user.is_active and user.is_staff):
        return False
    if settings.MCP_APPROVER:
        return bool(import_string(settings.MCP_APPROVER)(user, row))
    return user.pk == row.user_id or user.is_superuser


def apply(ctx, approval_id):
    """Run an approved action: the stored arguments, once, if the state the person saw still holds."""
    row = McpApproval.objects.filter(pk=approval_id, user=ctx.user).first()
    if row is None:
        raise ToolError('not_found', 'There is no such approval for this user.')
    if row.status == row.Status.DONE:
        result = Result.model_validate(row.result)
        result.warnings = [*result.warnings, 'This had already been done. Nothing was repeated.']
        return result
    status = current_status(row)
    if status != row.Status.APPROVED:
        raise ToolError('requires_approval' if status == row.Status.PENDING else 'conflict', {
            'pending': 'Still waiting for approval. Ask the user to open the approval link.',
            'rejected': 'The request was rejected. Do not try again unless the user asks.',
            'expired': 'The approval expired. Prepare the action again.',
            'stale': 'The data changed after the approval. Prepare the action again.',
            'running': 'This is running, or stopped before reporting back. Check the current state.',
            'failed': 'This was tried and failed. Check the current state, then prepare it again if needed.',
        }[status])
    cap = registry.capabilities().get(row.tool)
    if cap is None or cap.risk != registry.SENSITIVE or not McpControl.load().allows(cap.name):
        raise ToolError('not_found', 'This action is no longer available.')
    if cap.scope not in ctx.scopes:
        raise ToolError('permission_denied', f'This connection was not given the permission "{cap.scope}".')
    if not McpApproval.objects.filter(pk=row.pk, status=row.Status.APPROVED).update(status=row.Status.RUNNING):
        raise ToolError('conflict', 'This action is already running.')
    if ctx.record is not None:
        ctx.record.approval = row

    def close(status, result=None):
        McpApproval.objects.filter(pk=row.pk).update(status=status, result=result)

    try:
        with transaction.atomic():
            args = cap.args.model_validate(row.arguments)
            run = Context(ctx.user, client_name=ctx.client_name, locking=True)
            run.scopes, run.caller = ctx.scopes, ctx.caller
            stale = ''
            try:
                if tokens.digest(plain(cap.preview(run, args).state)) != row.state_hash:
                    stale = 'The data changed after the approval.'
            except ToolError as exc:  # it was possible when the person approved it, so something changed since
                stale = f'This is no longer possible: {exc.message}'
            if stale:
                close(row.Status.STALE)
            else:
                result = _finish(cap, _outcome(cap.run(run, args)))
    except Exception:
        close(row.Status.FAILED)
        raise
    if stale:
        raise ToolError('conflict', f'{stale} Prepare the action again so the user sees the current values.')
    result.approval = approval_info(row).model_copy(update={'status': 'done'})
    close(row.Status.DONE, plain(result.model_dump()))
    return result
