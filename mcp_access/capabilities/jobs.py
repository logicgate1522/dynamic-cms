"""Long jobs: plan, start, look, cancel. And the jobs that are ready to use on every website."""
from typing import Any, Literal
from uuid import UUID

from pydantic import Field, model_validator

from .. import eyes, jobs, registry
from ..models import McpJob
from ..registry import DRAFT, READ, SENSITIVE, WRITE, Args, capability
from ..context import plain
from ..results import Change, Outcome, Preview, ToolError
from .content import NO_PAGE, page_seo_row
from .seo import ChangeSeo
from .site import _pages

STEPS_SHOWN = 20
RISK = {'write': 'changes the live website', 'draft': 'prepares, visitors do not see it', 'sensitive': 'waits for approval on the approval page', 'read': 'only looks'}


class Plan(Args):
    job: str = Field(max_length=64, pattern=r'^[a-z][a-z0-9_]*$', description='Name of a ready job: check_pages, change_search_texts, several_calls, or another one that get_job lists')
    options: dict[str, Any] = Field({}, description='The options of that job. check_pages: {"paths": ["/"], "devices": ["phone"]}, both optional. change_search_texts: {"changes": [{"path", "title", "description"}]}. '
                                                    'several_calls: {"steps": [{"tool", "arguments"}]}')


@capability('plan_job', scope='cms:read', title='Plan a long job', risk=DRAFT, alone=True)
def plan_job(ctx, args: Plan):
    """Plan work that is too long for one answer, such as checking many pages or changing many search texts. Saves the exact steps and shows
    them; nothing is done yet. Show the user the steps and what they change, and call start_job only after a yes. A plan is kept for a day."""
    job, calls, offered = jobs.plan(ctx, args.job, args.options)
    risks = [offered[c.tool].risk for c in calls]
    changes = [Change(field=f'{n}. {c.title or offered[c.tool].title}' + (f': {x.field}' if x.field else ''), before=x.before, after=x.after) for n, c in enumerate(calls, 1) for x in c.changes]
    notes = [t for t in (
        WRITE in risks and f'{risks.count(WRITE)} steps change the live website at once, one after the other.',
        SENSITIVE in risks and f'{risks.count(SENSITIVE)} steps wait for approval when their turn comes. The job stands still until then.',
        not jobs.worker_alive() and jobs.OFF) if t]
    large = jobs.too_many(c.tool for c in calls)
    return Outcome(data={'job_id': job.pk, 'job': job.title, 'steps': [{'step': n, 'what': c.title or offered[c.tool].title, 'tool': c.tool, 'effect': RISK[offered[c.tool].risk], **({} if c.changes else {'arguments': c.arguments})}
                                                                     for n, c in enumerate(calls, 1)],
                         'next': f'More than {large.many} pages: call start_large_job with this job_id and give the user the approval link. That page shows every old and new text.' if large
                         else 'Show this to the user. After a yes: start_job with this job_id.'}, changes=changes, warnings=notes)


class Start(Args):
    job_id: UUID
    step: Literal['again', 'skip'] | None = Field(None, description='Only for a paused job: do the step it stopped at again, or leave it out. The user decides')


def _short(job):
    return {'job_id': job.pk, 'job': job.title, 'status': job.status, 'reason': job.reason, 'created_at': job.created_at}


@capability('start_job', scope='cms:read', title='Start a long job', risk=WRITE, alone=True)
def start_job(ctx, args: Start):
    """Start a planned job after the user said yes to its steps, or go on with a paused one. It then runs on the server, step by step, also while
    this chat is closed, and ends if this connection is removed. Tell the user that you look again when they ask; do not wait for it here."""
    job, note = jobs.start(ctx, jobs.find(ctx, args.job_id), args.step)
    return Outcome(data={**_short(job), 'steps': job.steps.count(), 'next': 'get_job shows how far it is.'}, resource=f'job:{job.pk}', warnings=[note] if note else [], recovery='cancel_job stops it; steps already done stay done.')


class Large(Args):
    job_id: UUID


def _large_preview(ctx, args):
    job = jobs.find(ctx, args.job_id)
    if job.status != McpJob.Status.PLANNED:
        raise ToolError('conflict', f'This job is {job.get_status_display().lower()}, not waiting to start.')
    steps, kind = list(job.steps.all()), jobs.kinds().get(job.kind)
    if kind is None or not jobs.too_many(s.tool for s in steps):
        raise ToolError('conflict', 'This job needs no approval as a whole. Use start_job.')
    if not jobs.worker_alive():
        raise ToolError('external_service_unavailable', jobs.OFF + ' The plan is kept.')
    changes = []
    for s in steps:
        now = plain(kind.state(s.arguments))
        if jobs.tokens.digest(now) != s.state_hash:
            raise ToolError('conflict', f'Step {s.number} ({s.title}): somebody changed this after the plan was made. Plan it again.')
        changes += [Change(field=f'{s.title}: {k.replace("_", " ")}', before=now[k], after=s.arguments[k]) for k in now if now[k] != s.arguments[k]]
    return Preview(summary=f'{job.title}: {len(steps)} pages, LIVE, one after the other', changes=changes, state=[[s.number, s.arguments, s.state_hash] for s in steps],
                   warnings=['Visitors and search engines get the new texts at once. A page that somebody changes in the meantime is left alone.'])


@capability('start_large_job', scope='cms:read', title='Start a large job', risk=SENSITIVE, preview=_large_preview, alone=True)
def start_large_job(ctx, args: Large):
    """Start a planned job that changes more pages than a yes in the chat may cover, such as the search texts of more than 5 pages. The approval page
    shows every old and new text. After apply_approved_action it runs like any other job: get_job shows how far it is."""
    job, note = jobs.start(ctx, jobs.find(ctx, args.job_id), approved=True)
    return Outcome(data={**_short(job), 'steps': job.steps.count(), 'next': 'get_job shows how far it is.'}, resource=f'job:{job.pk}', warnings=[note] if note else [], recovery='cancel_job stops it; steps already done stay done.')


class Look(Args):
    job_id: UUID | None = Field(None, description='Leave out to list your jobs and the ready jobs with their options')
    from_step: int = Field(1, ge=1, le=jobs.MAX_STEPS, description=f'{STEPS_SHOWN} steps are shown at a time')


@capability('get_job', scope='cms:read', title='See a long job', untrusted=True)
def get_job(ctx, args: Look):
    """How far a long job is, what each step brought, and what it waits for. `waiting`: give the user the approval link of that step.
    `paused`: tell the user the reason, let them choose, then start_job with step "again" or "skip". Without a job_id: your latest jobs and
    all ready jobs with their options. Do not call this in a loop: once a minute is plenty."""
    if args.job_id is None:
        offered = {c.name for c in _offered(ctx)}
        return {'jobs': [_short(j) for j in McpJob.objects.filter(user=ctx.user)[:20]], 'worker_running': jobs.worker_alive(),
                'ready_jobs': [{'job': k.name, 'title': k.title, 'what': k.description, 'options': k.args.model_json_schema()} for k in jobs.kinds().values()],
                'tools_for_several_calls': sorted(n for n in offered if _allowed_step(registry.capabilities()[n]))}
    job = jobs.find(ctx, args.job_id)
    steps, kind = list(job.steps.select_related('approval')), jobs.kinds().get(job.kind)
    may = {c.name for c in _offered(ctx)}
    out = []
    for s in steps[args.from_step - 1:args.from_step - 1 + STEPS_SHOWN]:
        row = {'step': s.number, 'what': s.title, 'tool': s.tool, 'status': s.status, **({'note': s.note} if s.note else {})}
        if s.result:
            row['result'] = s.result if s.tool in may else 'This connection has no permission for it.'
        if s.status == 'asked' and s.approval:
            row['approval'] = jobs.gateway.approval_info(s.approval).model_dump()
        out.append(row)
    count = {}
    for s in steps:
        count[s.status] = count.get(s.status, 0) + 1
    data = {**_short(job), 'progress': f'{sum(s.status in jobs.FINISHED for s in steps)} of {len(steps)} steps', 'count': count, 'started_at': job.started_at, 'finished_at': job.finished_at,
            'steps': out, 'more_steps_from': args.from_step + STEPS_SHOWN if len(steps) >= args.from_step + STEPS_SHOWN else None}
    if kind and kind.report and all(s.tool in may for s in steps):
        data['summary'] = kind.report([(s, (s.result or {}).get('data')) for s in steps])
    notes = [t for t in (job.status in McpJob.OPEN and not jobs.worker_alive() and jobs.OFF,
                         job.status in ('cancelled', 'stopped') and count.get('running') and 'One call was under way when it ended; look at that step again in a minute.') if t]
    return Outcome(data=data, warnings=notes)


def _offered(ctx):
    return jobs.gateway.allowed(ctx.scopes)


class JobId(Args):
    job_id: UUID


@capability('cancel_job', scope='cms:read', title='Cancel a long job', risk=WRITE, alone=True)
def cancel_job(ctx, args: JobId):
    """Stop a planned, running, waiting or paused job for good. Steps already done stay done; an open approval of it is withdrawn."""
    job = jobs.find(ctx, args.job_id)
    busy = jobs.cancel(job)
    return Outcome(data={**_short(job), 'steps_done': job.steps.filter(status='done').count()}, resource=f'job:{job.pk}', warnings=['The call that was under way still finishes. Nothing after it runs.'] if busy else [])


# ---------------------------------------------------------------- ready jobs

class CheckPages(Args):
    paths: list[str] | None = Field(None, min_length=1, max_length=30, description='Paths from list_pages. Left out: the home page and the pages nearest to it')
    devices: list[Literal['phone', 'tablet', 'desktop']] = Field(['phone', 'desktop'], min_length=1, max_length=3)


def _found(data):
    """Of a check only the faults: a few examples of each."""
    return {k: data[k] for k in ('path', 'device', 'status')} | {'faults': [{'fault': f['fault'], 'how_many': len(f['found']), 'examples': f['found'][:3]} for f in data['faults']]}


def _pages_report(rows):
    same, clean = {}, []
    for step, kept in rows:
        if kept and not kept['faults']:
            clean.append(f'{kept["path"]} ({kept["device"]})')
        for f in (kept or {}).get('faults', []):
            row = same.setdefault(f['fault'], {'fault': f['fault'], 'pages': [], 'examples': f['examples']})
            row['pages'].append(f'{kept["path"]} ({kept["device"]})')
    return {'faults': sorted(same.values(), key=lambda r: -len(r['pages'])), 'without_faults': clean, 'could_not_be_checked': [s.title for s, _ in rows if s.status == 'failed']}


@jobs.ready_job('check_pages', title='Check pages for faults', carry_on=True, pause=6, keep=_found, report=_pages_report)
def check_pages(ctx, args: CheckPages):
    """Opens many pages, one after the other, on the chosen devices and lists what is wrong for visitors, the same fault on several pages once."""
    if not eyes.is_on():
        raise ToolError('external_service_unavailable', eyes.OFF)
    paths = args.paths
    if paths is None:
        live = [p for p, v in _pages().items() if v['status'] in ('live', 'published')]
        paths = sorted({'/', *live}, key=lambda p: (p.strip('/').count('/') + bool(p.strip('/')), p))[:12]
    return [jobs.Call('check_page', {'path': p, 'device': d}, f'{p} on a {d}') for p in dict.fromkeys(paths) for d in dict.fromkeys(args.devices)]


class SearchTexts(Args):
    changes: list[ChangeSeo] = Field(min_length=1, max_length=jobs.MAX_STEPS, description='One entry per page, with the new texts as in update_page_seo')

    @model_validator(mode='after')
    def once_each(self):
        paths = [c.path.strip('/') for c in self.changes]
        if len(set(paths)) != len(paths):
            raise ValueError('Name every page once.')
        return self


SAVED_AT = {'title': ('seoTitle',), 'description': ('metaDescription',), 'primary_keyword': ('keywords', 'primary'), 'secondary_keywords': ('keywords', 'secondary'),
            'share_title': ('social', 'ogTitle'), 'share_description': ('social', 'ogDescription')}


def _search_texts(arguments):
    """The present values of what this step is going to change."""
    row = page_seo_row(arguments['path'])
    out = {}
    for name in sorted(set(arguments) - {'path'}):
        value = row.data if row else None
        for key in SAVED_AT[name]:
            value = value.get(key) if isinstance(value, dict) else None
        out[name] = value
    return out


def _undo(rows):
    return {'changed': [s.arguments['path'] for s, _ in rows if s.status == 'done'], 'not_changed': [{'path': s.arguments['path'], 'why': s.note} for s, _ in rows if s.status in ('failed', 'skipped')],
            'undo': 'Each finished step names its own undo under `recovery`.'}


@jobs.ready_job('change_search_texts', title='Change the search texts of many pages', carry_on=True, report=_undo, state=_search_texts)
def change_search_texts(ctx, args: SearchTexts):
    """Changes search titles, descriptions, keywords or share texts of many pages, LIVE, one page after the other. First audit_site_seo, then write the
    new texts yourself, then plan this: the plan keeps your suggestions and shows them beside the present texts until the user says yes. A page somebody changes in the meantime is left alone."""
    out = []
    for c in args.changes:
        ask = c.model_dump(exclude_unset=True, exclude_none=True)
        if page_seo_row(c.path) is None:
            raise ToolError('not_found', NO_PAGE.format(c.path))
        now = _search_texts(ask)
        out.append(jobs.Call('update_page_seo', ask, f'Search texts of {c.path or "/"}', [Change(field=k, before=now[k], after=ask[k]) for k in now if now[k] != ask[k]], now))
    return out


class OneCall(Args):
    tool: str = Field(max_length=80)
    arguments: dict[str, Any] = {}


class Calls(Args):
    steps: list[OneCall] = Field(min_length=1, max_length=jobs.MAX_STEPS)


def _allowed_step(cap):
    return cap.risk != READ and not cap.alone


@jobs.ready_job('several_calls', title='Several changes one after the other')
def several_calls(ctx, args: Calls):
    """Your own fixed list of changes with the existing tools, in this order. It pauses at the first one that fails, and waits at each one that needs approval.
    Only tools that change something; look things up directly before planning. A step cannot use the answer of an earlier one."""
    known = registry.capabilities()
    for n, s in enumerate(args.steps, 1):
        if s.tool in known and known[s.tool].risk == READ:
            raise ToolError('invalid_input', f'Step {n}: {s.tool} only looks things up. Call it directly.')
    return [jobs.Call(s.tool, s.arguments) for s in args.steps]
