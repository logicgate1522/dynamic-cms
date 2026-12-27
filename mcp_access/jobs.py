"""Work that takes longer than one answer of a chat.

A job is a fixed list of steps, and a step is one call of an existing tool through the gateway. So a job has no power of its own:
permission, limits, approval and the activity log are those of a normal call, asked again for every step.

  plan (steps saved, nothing done) -> start -> the worker (`manage.py mcp_worker`) makes one call after the other -> done

Three promises, and what keeps them:
- It ends with the access of the connection that started it: tokens.still_connected before every step.
- No call is made twice: its request id is saved before the call, and McpCall accepts an id once. If the worker is killed during a call,
  the activity log says what became of it. If even that does not know, a read is repeated; a change stops the job and a person decides.
- Two workers never have the same job: it is claimed with one conditional UPDATE, and every later change requires that the claim still holds.

A project adds its own ready jobs in its capability modules with @ready_job.
"""
import inspect
import json
import logging
import typing
import uuid
from dataclasses import dataclass, field
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from . import gateway, registry, tokens
from .context import plain
from .models import McpApproval, McpCall, McpControl, McpJob, McpJobStep
from .registry import READ, Args, RegistryError
from .results import ToolError

log = logging.getLogger('mcp')

MAX_STEPS = 60
MAX_OPEN = 3                         # jobs of one person at the same time
MAX_PLANS = 20                       # unstarted plans of one person
PLAN_LIVES = timedelta(hours=24)
RUN_LIVES = timedelta(hours=24)      # from the start or the last decision; waiting for approvals included
KEPT = timedelta(days=30)            # finished jobs with their results
LEASE = timedelta(minutes=5)         # longer than any single call
WORKER_SEEN = timedelta(minutes=3)
READ_ATTEMPTS = 3
APPROVAL_POLL = timedelta(seconds=5)
APPLY_LIMIT = timedelta(minutes=10)
KEPT_RESULT = 12_000                 # characters per step

Job, Step = McpJob.Status, McpJobStep.Status
FINISHED = (Step.DONE, Step.FAILED, Step.SKIPPED)
OFF = 'Nothing is working on long jobs on this server at the moment. Ask the person who runs it (MCP_GUIDE.md, "Long jobs").'


# ---------------------------------------------------------------- ready jobs

@dataclass(frozen=True)
class Call:
    """One planned step. `changes`: what it will change, for the preview. `state`: what must still be true when it runs."""
    tool: str
    arguments: dict
    title: str = ''
    changes: list = field(default_factory=list)
    state: typing.Any = None


@dataclass(frozen=True)
class Kind:
    name: str
    title: str
    description: str
    args: type[Args]
    plan: typing.Callable
    module: str
    carry_on: bool
    pause: int
    keep: typing.Callable | None
    report: typing.Callable | None
    state: typing.Callable | None


_kinds = {}


def ready_job(name, *, title, carry_on=False, pause=3, keep=None, report=None, state=None):
    """Registers `plan(ctx, args) -> [Call]`.
    carry_on: a step that was refused does not stop the rest (only when the steps do not need each other).
    pause: seconds between steps, so the person's own chat is not slowed down.
    keep(data): what to store of a READ step's answer; without it nothing is stored. Never keep personal data.
    report([(step, kept)]): a summary for get_job. state(arguments): compared with Call.state just before the step runs."""
    def register(fn):
        args = typing.get_type_hints(fn).get(list(inspect.signature(fn).parameters)[1])
        if name in _kinds and _kinds[name].module != fn.__module__:
            raise RegistryError(f'Ready job "{name}": already registered by {_kinds[name].module}.')
        if not (isinstance(args, type) and issubclass(args, Args)) or not inspect.getdoc(fn):
            raise RegistryError(f'Ready job "{name}": needs an Args model and a docstring.')
        _kinds[name] = Kind(name, title, ' '.join(inspect.getdoc(fn).split()), args, fn, fn.__module__, carry_on, pause, keep, report, state)
        return fn
    return register


def kinds():
    from django.conf import settings
    registry.capabilities()  # loads the modules
    return {n: k for n, k in sorted(_kinds.items()) if k.module in settings.MCP_CAPABILITY_MODULES}


# ---------------------------------------------------------------- what the tools do

def plan(ctx, name, options):
    """Save the exact steps. Nothing is done yet."""
    kind = kinds().get(name)
    if kind is None:
        raise ToolError('not_found', f'There is no ready job called {name}. Choose from: {", ".join(kinds())}.')
    try:
        args = gateway._parse(kind, options)
    except ToolError as exc:
        raise ToolError(exc.code, f'{exc.message}. get_job without a job_id shows the options of every ready job.', exc.fields) from None
    calls = kind.plan(ctx, args)
    if not 1 <= len(calls) <= MAX_STEPS:
        raise ToolError('invalid_input', f'A job has 1 to {MAX_STEPS} steps, this would have {len(calls)}.' if calls else 'There is nothing to do.')
    offered = {c.name: c for c in gateway.allowed(ctx.scopes)}
    for n, call in enumerate(calls, 1):
        cap = offered.get(call.tool)
        if cap is None:
            raise ToolError('permission_denied', f'Step {n}: this connection has no tool {call.tool}.')
        if cap.alone:
            raise ToolError('invalid_input', f'Step {n}: {call.tool} cannot be part of a job. Call it directly.')
        try:
            gateway._parse(cap, call.arguments)
        except ToolError as exc:
            raise ToolError(exc.code, f'Step {n}, {call.tool}: {exc.message}', exc.fields) from None
    large = too_many(c.tool for c in calls)
    if large and any(c.state is None for c in calls):  # nobody could be shown what is there now
        raise ToolError('invalid_input', f'More than {large.many} steps with {large.name}. Use the ready job made for it (for search texts: change_search_texts), so that a person sees every old and new text on one page.')
    mine = McpJob.objects.filter(user=ctx.user, status=Job.PLANNED)
    mine.filter(created_at__lt=timezone.now() - PLAN_LIVES).delete()
    if mine.count() >= MAX_PLANS:
        raise ToolError('conflict', f'{MAX_PLANS} plans are waiting already. Cancel some of them first.')
    with transaction.atomic():
        job = McpJob.objects.create(kind=kind.name, title=kind.title, user=ctx.user, client_name=ctx.client_name)
        McpJobStep.objects.bulk_create([McpJobStep(
            job=job, number=n, tool=c.tool, arguments=plain(c.arguments), title=(c.title or offered[c.tool].title)[:300],
            state_hash='' if c.state is None else tokens.digest(plain(c.state))) for n, c in enumerate(calls, 1)])
    return job, calls, offered


def find(ctx, job_id):
    job = McpJob.objects.filter(pk=job_id, user=ctx.user).first()
    if job is None:
        raise ToolError('not_found', 'There is no such job of this user.')
    return job


def worker_alive():
    now = timezone.now()
    seen = McpControl.load().jobs_seen_at
    return bool(seen and seen > now - WORKER_SEEN) or McpJob.objects.filter(status__in=McpJob.OPEN, lease_until__gt=now).exists()


def too_many(calls):
    """The first tool that a list of steps calls more often than may start on a yes in the chat, or None."""
    known, count = registry.capabilities(), {}
    for tool in calls:
        count[tool] = count.get(tool, 0) + 1
    return next((known[t] for t, n in count.items() if t in known and known[t].many and n > known[t].many), None)


def start(ctx, job, step=None, *, approved=False):
    """Start a plan, or go on with a paused job: `step` is 'again' or 'skip' for the step it paused at. From here on it belongs to this connection."""
    if job.status in McpJob.OPEN:
        return job, 'It is already running. Nothing was started twice.'
    if job.status not in (Job.PLANNED, Job.PAUSED):
        raise ToolError('conflict', f'This job is {job.get_status_display().lower()}. Plan a new one.')
    if job.status == Job.PLANNED and job.created_at < timezone.now() - PLAN_LIVES:
        raise ToolError('conflict', 'This plan is older than a day. Plan it again so the user sees the present values.')
    if job.status == Job.PLANNED and not approved and too_many(job.steps.values_list('tool', flat=True)):
        raise ToolError('requires_approval', 'This job changes too much to start on a yes in the chat. Call start_large_job: a person sees every old and new text on the approval page.')
    if job.status == Job.PAUSED and step is None:
        raise ToolError('invalid_input', f'It paused: {job.reason} Ask the user, then send step="again" or step="skip".')
    if not worker_alive():
        raise ToolError('external_service_unavailable', OFF + ' The plan is kept.')
    now, before = timezone.now(), job.status
    with transaction.atomic():
        get_user_model().objects.select_for_update().get(pk=ctx.user.pk)  # two starts at once must not pass the limit together
        if McpJob.objects.filter(user=ctx.user, status__in=McpJob.OPEN).count() >= MAX_OPEN:
            raise ToolError('conflict', f'{MAX_OPEN} jobs are running already. Wait for one to finish or cancel it.')
        fresh = {'started_at': now} if before == Job.PLANNED else {}
        if not McpJob.objects.filter(pk=job.pk, status=before).update(
                status=Job.RUNNING, reason='', scopes=sorted(ctx.scopes), client_name=ctx.client_name, worker=None, lease_until=None, next_at=now, deadline=now + RUN_LIVES,
                **tokens.connection(ctx.caller.token), **fresh):
            raise ToolError('conflict', 'This job was changed a moment ago. Look at it again.')
        if before == Job.PAUSED:
            _decide(job, step)
    job.refresh_from_db()
    return job, ''


def _decide(job, choice):
    row = job.steps.filter(status__in=(Step.FAILED, Step.UNCLEAR)).order_by('-number').first()
    if row is None:
        return
    if choice == 'skip':
        row.status, row.note = Step.SKIPPED, f'Skipped by the user. {row.note}'.strip()
    elif row.approval and row.approval.status == McpApproval.Status.DONE:
        row.status, row.note = Step.ASKED, ''  # it was done after all: only fetch the answer
    elif row.status == Step.UNCLEAR and not row.approval and (known := _from_log(row)):
        row.status, row.note = known
    else:
        row.status, row.approval, row.request_id, row.attempts, row.note = Step.READY, None, None, 0, ''
    row.save()


def cancel(job, reason='Cancelled by the user.'):
    """True if a call was under way: that one still finishes."""
    if not _close(job.pk, Job.CANCELLED, reason, (*McpJob.OPEN, Job.PLANNED, Job.PAUSED)):
        job.refresh_from_db()
        raise ToolError('conflict', f'This job is already {job.get_status_display().lower()}.')
    job.refresh_from_db()
    return job.steps.filter(status=Step.RUNNING).exists()


def _close(pk, status, reason, was, **more):
    with transaction.atomic():
        done = McpJob.objects.filter(pk=pk, status__in=was, **more).update(
            status=status, reason=reason, finished_at=timezone.now(), worker=None, lease_until=None, next_at=None)
        if done:
            _withdraw(pk)
    return bool(done)


def _withdraw(pk):
    """An approval nobody will use must not stay open."""
    A = McpApproval.Status
    asked = McpJobStep.objects.filter(job_id=pk, status=Step.ASKED)
    McpApproval.objects.filter(pk__in=asked.values('approval_id'), status__in=(A.PENDING, A.APPROVED)).update(status=A.REJECTED, decided_at=timezone.now())
    asked.update(status=Step.FAILED, note='The job ended before this was done.')


# ---------------------------------------------------------------- the worker

class Lost(Exception):
    """The job was cancelled or belongs to another worker now."""


def seen():
    McpControl.objects.get_or_create(pk=1)
    McpControl.objects.filter(pk=1).update(jobs_seen_at=timezone.now())  # this field only: never the switch beside it


def claim(worker):
    now = timezone.now()
    due = McpJob.objects.filter(status__in=McpJob.OPEN, next_at__lte=now).filter(Q(lease_until__isnull=True) | Q(lease_until__lt=now))
    for pk in list(due.order_by('next_at').values_list('pk', flat=True)[:5]):
        if due.filter(pk=pk).update(worker=worker, lease_until=now + LEASE):
            return McpJob.objects.get(pk=pk)
    return None


def work_once(worker):
    """One step of one job. False when nothing is due."""
    job = claim(worker)
    if job is None:
        return False
    try:
        wait = _advance(job, worker)
        # Still ours and still open: give it back until the next step is due.
        McpJob.objects.filter(pk=job.pk, worker=worker, status__in=McpJob.OPEN).update(worker=None, lease_until=None, next_at=timezone.now() + wait)
    except Lost:
        pass
    except Exception:
        log.exception('mcp job failed job=%s', job.pk)
        return True  # it keeps the claim; when that runs out, the job is taken up like after a restart
    if McpJob.objects.filter(pk=job.pk).exclude(status__in=McpJob.OPEN).exists():
        with transaction.atomic():
            _withdraw(job.pk)  # cancelled while the call that asked for it was under way
    return True


def _advance(job, worker):
    """Bring the job one step further. Returns how long to wait before the next one."""
    def stop(reason):
        _close(job.pk, Job.STOPPED, reason, McpJob.OPEN, worker=worker)
        raise Lost

    if timezone.now() > job.deadline:
        stop('It took longer than a day.')
    if not tokens.is_on():
        stop('AI access was switched off.')
    caller = tokens.still_connected(job.user_id, job.family, job.token_id, job.scopes)
    if caller is None:
        stop('The app that started it is no longer connected, or the person may no longer use AI access.')
    kind = kinds().get(job.kind)
    if kind is None:
        stop('This kind of job no longer exists.')
    step = job.steps.exclude(status__in=FINISHED).first()
    if step is None:
        _close(job.pk, Job.DONE, '', McpJob.OPEN, worker=worker)
        raise Lost

    if step.status == Step.RUNNING:  # an earlier worker did not come back from this call
        known = _from_log(step)
        if known:
            _set(step, *known)
        elif _may_repeat(step):
            _set(step, Step.READY)
        else:
            _set(step, Step.UNCLEAR, 'The server stopped during this change, and the log does not say whether it was made. Check the present state first.')
        return _after(job, worker, kind, step)
    if step.status == Step.ASKED:
        return _approval(job, worker, kind, step, caller)
    if step.state_hash and kind.state and tokens.digest(plain(kind.state(step.arguments))) != step.state_hash:
        _set(step, Step.FAILED, 'Somebody changed this after the plan was made, so it was left alone.')
        return _after(job, worker, kind, step)
    result = _call(job, worker, step, caller, step.tool, step.arguments)
    cap = registry.capabilities().get(step.tool)
    reads = cap is not None and cap.risk == READ
    code = (result['error'] or {}).get('code')
    if result['status'] == 'completed':
        _set(step, Step.DONE, result=_kept(kind, reads, result), called=True)
    elif result['status'] == 'approval_required':
        _set(step, Step.ASKED, approval_id=result['approval']['id'], called=True)
    elif code == 'rate_limited':  # refused before anything happened
        _set(step, Step.READY, called=True)
        return timedelta(seconds=30)
    elif not reads and (code in ('external_service_unavailable', 'internal_error') or (code == 'conflict' and cap and cap.once and step.attempts > 1)):
        _set(step, Step.UNCLEAR, f'{result["error"]["message"]} It may or may not have been made: check the present state first.', called=True)
    elif code == 'external_service_unavailable' and step.attempts < READ_ATTEMPTS:
        _set(step, Step.READY, called=True)
        return timedelta(seconds=20)
    else:
        _set(step, Step.FAILED, result['error']['message'][:1000], called=True)
    return _after(job, worker, kind, step)


def _after(job, worker, kind, step, ask=False):
    """What a step's outcome means for the whole job. `ask`: a person decides, also where other steps could go on."""
    if step.status == Step.ASKED:
        McpJob.objects.filter(pk=job.pk, worker=worker, status__in=McpJob.OPEN).update(status=Job.WAITING)
        return APPROVAL_POLL
    if step.status == Step.UNCLEAR or (step.status == Step.FAILED and (ask or not kind.carry_on)):
        McpJob.objects.filter(pk=job.pk, worker=worker, status__in=McpJob.OPEN).update(
            status=Job.PAUSED, reason=f'Step {step.number} ({step.title}): {step.note}', worker=None, lease_until=None, next_at=None)
        raise Lost
    McpJob.objects.filter(pk=job.pk, worker=worker, status=Job.WAITING).update(status=Job.RUNNING)
    last = not job.steps.exclude(status__in=FINISHED).exists()
    return timedelta(0) if last or step.status == Step.READY else timedelta(seconds=kind.pause)


def _approval(job, worker, kind, step, caller):
    A, row = McpApproval.Status, step.approval
    state = gateway.current_status(row) if row else 'expired'
    if state == A.PENDING:
        return APPROVAL_POLL
    if state == A.RUNNING:  # the assistant itself is applying it, or something died while doing so
        if timezone.now() < row.expires_at + APPLY_LIMIT:
            return APPROVAL_POLL
        _set(step, Step.UNCLEAR, 'The approved change did not report back. Check the present state first.')
    elif state in (A.APPROVED, A.DONE):  # done: the assistant applied it itself; this only fetches the saved answer
        result = _call(job, worker, step, caller, 'apply_approved_action', {'approval_id': str(row.pk)})
        row.refresh_from_db()
        if result['status'] == 'completed':
            _set(step, Step.DONE, result=_kept(kind, False, {**result, 'data': None}), called=True)
        elif gateway.current_status(row) == A.APPROVED and result['error']['code'] != 'rate_limited':
            _set(step, Step.FAILED, result['error']['message'][:1000], called=True)
        else:  # its new status says what happened; decide on that next time
            _set(step, Step.ASKED, called=True)
            return timedelta(seconds=30) if result['error']['code'] == 'rate_limited' else timedelta(0)
    elif state == A.REJECTED:
        _set(step, Step.FAILED, 'Rejected on the approval page.')
        _close(job.pk, Job.STOPPED, f'Step {step.number} ({step.title}) was rejected on the approval page. Nothing after it was done.', McpJob.OPEN, worker=worker)
        raise Lost
    elif state == A.FAILED:
        _set(step, Step.UNCLEAR, 'It was approved and tried, and failed. Check the present state first.')
    else:
        _set(step, Step.FAILED, {'expired': 'Nobody approved it in time.', 'stale': 'The data changed after the approval.'}.get(state, state) + ' "again" prepares a new approval.')
        return _after(job, worker, kind, step, ask=True)
    return _after(job, worker, kind, step)


def _call(job, worker, step, caller, tool, arguments):
    """Mark, then call. The mark needs an open job that is still ours, so nothing starts after a cancel."""
    was, step.request_id = step.request_id, uuid.uuid4()
    with transaction.atomic():
        if not McpJob.objects.filter(pk=job.pk, worker=worker, status__in=McpJob.OPEN).update(lease_until=timezone.now() + LEASE):
            raise Lost
        if not McpJobStep.objects.filter(pk=step.pk, status=step.status, request_id=was).update(
                status=Step.RUNNING, request_id=step.request_id, attempts=step.attempts + 1):
            raise Lost
    step.status, step.attempts = Step.RUNNING, step.attempts + 1
    return gateway.invoke_for(caller, tool, arguments, step.request_id)


def _set(step, status, note='', *, called=False, **values):
    """Save what became of a step, unless somebody else has moved it on. What a finished call brought is kept even if the job was cancelled meanwhile."""
    if not McpJobStep.objects.filter(pk=step.pk, status=step.status, request_id=step.request_id).update(status=status, note=note, **values):
        raise Lost
    step.refresh_from_db()
    if called:
        log.info('mcp job=%s step=%s tool=%s status=%s', step.job_id, step.number, step.tool, status)


def _from_log(step):
    """(status, note) of a call whose worker did not come back, as the activity log has it. None if it does not know."""
    if step.approval_id:  # it was applying an approval, and that has a status of its own
        return Step.ASKED, ''
    call = McpCall.objects.select_related('approval').filter(request_id=step.request_id).first()
    if call is None:
        return Step.READY, ''  # it was never made
    if call.status == 'completed':
        return Step.DONE, 'Done. The server restarted before its details were saved.'
    if call.status == 'error' and call.error_code == 'rate_limited':
        return Step.READY, ''
    if call.status == 'error' and call.error_code not in ('internal_error', 'external_service_unavailable'):
        return Step.FAILED, f'It was refused ({call.error_code}).'
    if call.status == 'approval_required':  # nobody saw that link; prepare it again
        McpApproval.objects.filter(pk=call.approval_id, status__in=('pending', 'approved')).update(status='rejected', decided_at=timezone.now())
        return Step.READY, ''
    return None


def _may_repeat(step):
    """A read, or a tool with its own key against running twice (the gateway then answers from memory or refuses)."""
    cap = registry.capabilities().get(step.tool)
    return cap is not None and step.attempts < READ_ATTEMPTS and (cap.risk == READ or cap.once)


def _kept(kind, reads, result):
    if reads:
        kept = {'data': kind.keep(result['data'])} if kind.keep else {}
    else:  # what the approval and the log keep of a change too; `data` can hold more about people than anybody asked for
        kept = gateway.redact({k: result[k] for k in ('resource', 'changes', 'warnings', 'recovery') if result.get(k)})
    kept = plain(kept)
    if len(json.dumps(kept)) > KEPT_RESULT:
        kept = {**{k: v for k, v in kept.items() if k in ('resource', 'recovery')}, 'too_long': 'The details were too long to keep.'}
    return kept


def cleanup():
    now = timezone.now()
    McpJob.objects.filter(status=Job.PLANNED, created_at__lt=now - PLAN_LIVES).delete()
    McpJob.objects.filter(status=Job.PAUSED, deadline__lt=now - KEPT).delete()
    return McpJob.objects.filter(finished_at__lt=now - KEPT).delete()[1].get('mcp_access.McpJob', 0)
