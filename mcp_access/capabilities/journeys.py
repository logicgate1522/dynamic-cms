"""Journeys (R36): how visitors move through the site — traffic, funnels, flows, pages and single visits.

Everything here is pseudonymous: a visit has no name, email, IP or device id. Contacts stay with staff (R33)."""
from typing import Literal

from pydantic import Field

from api.journey_views import (JourneyFlowView, JourneyFunnelDetailView, JourneyFunnelsView, JourneyFunnelSuggestView,
                               JourneyLiveView, JourneyOverviewView, JourneyPagesView, JourneyVisitDetailView, JourneyVisitsView)

from ..registry import WRITE, Args, capability
from ..results import Outcome, ToolError

Dimension = Literal['channel', 'source', 'campaign', 'medium', 'device', 'country', 'landing', 'browser', 'os', 'in_app']


class Period(Args):
    days: int = Field(30, ge=1, le=400, description='The last N days (today included)')
    date_from: str | None = Field(None, pattern=r'^\d{4}-\d{2}-\d{2}$', description='Instead of days: first day, YYYY-MM-DD')
    date_to: str | None = Field(None, pattern=r'^\d{4}-\d{2}-\d{2}$', description='Last day, YYYY-MM-DD')
    channel: str | None = Field(None, max_length=30, description='paid_search, paid_social, display, organic_search, organic_social, ai, email, referral, affiliate, direct')
    device: Literal['mobile', 'tablet', 'desktop'] | None = None
    country: str | None = Field(None, pattern=r'^[A-Z]{2}$')
    landing: str | None = Field(None, max_length=300, pattern=r'^/', description='Only visits that started on this page')
    source: str | None = Field(None, max_length=100)
    campaign: str | None = Field(None, max_length=100)
    converted: bool | None = None

    def query(self):
        q = {'days': self.days, 'from': self.date_from, 'to': self.date_to, 'channel': self.channel, 'device': self.device,
             'country': self.country, 'landing': self.landing, 'source': self.source, 'campaign': self.campaign,
             'converted': None if self.converted is None else ('1' if self.converted else '0')}
        return {k: v for k, v in q.items() if v is not None}


@capability('get_site_analytics', scope='analytics:read', title='Website traffic and journeys')
def get_site_analytics(ctx, args: Period):
    """Visits, visitors, engaged and converted visits against the period before, per day; where visits come from (channels,
    sources, campaigns), where they land and leave, devices and countries; the stage ladder (arrived, engaged, interested,
    ready to act, started, converted) and plain-language insights. Use it first for any question about traffic or results."""
    return ctx.call(JourneyOverviewView, query=args.query())


@capability('list_funnels', scope='analytics:read', title='List funnels')
def list_funnels(ctx, args: Args):
    """The funnels staff follow, each with its ordered steps. Funnels marked auto are built from the business (its forms,
    offerings, articles and shop) and follow the site when it changes."""
    return ctx.call(JourneyFunnelsView)


class FunnelReport(Period):
    funnel_id: int = Field(ge=1, description='id from list_funnels')
    breakdown: Dimension | None = Field(None, description='Split every step by this, e.g. channel or device')


@capability('get_funnel_report', scope='analytics:read', title='Funnel report')
def get_funnel_report(ctx, args: FunnelReport):
    """How many visits (or visitors) reached each step in order, the share kept from the step before, the typical time
    between steps, where people went instead of the next step, the biggest drop, a per-day completion rate and an optional split."""
    return ctx.call(JourneyFunnelDetailView, query={**args.query(), 'breakdown': args.breakdown or ''}, pk=args.funnel_id)


class Flow(Period):
    mode: Literal['landing', 'from', 'converting'] = Field('landing', description='from the landing page, from one page, or the pages before converting')
    page: str | None = Field(None, max_length=300, pattern=r'^/', description='For mode=from')
    depth: int = Field(4, ge=2, le=6)


@capability('get_journey_flow', scope='analytics:read', title='Page-to-page flow')
def get_journey_flow(ctx, args: Flow):
    """The paths visits take through the site, page by page (a flow diagram as nodes and links), the most common
    complete paths and how often each one converts."""
    q = args.query()
    q.pop('landing', None)
    q.update({'mode': args.mode, 'depth': args.depth})
    if args.mode == 'from':
        if not args.page:
            raise ToolError('invalid_input', 'mode=from needs page, e.g. "/pricing".')
        q['page'] = args.page
    return ctx.call(JourneyFlowView, query=q)


@capability('get_page_performance', scope='analytics:read', title='Page performance')
def get_page_performance(ctx, args: Period):
    """Every page: views, visits, real reading time, scroll depth, entries, exits and exit rate, and how often the visits
    that saw it converted compared with the average (lift). Shows which content sells and where people give up."""
    return ctx.call(JourneyPagesView, query=args.query())


class Visits(Period):
    reached_stage: int | None = Field(None, ge=0, le=5, description='Visits that got at least this far (0 arrived … 5 converted)')
    stopped_at: int | None = Field(None, ge=0, le=5, description='Visits whose furthest stage was exactly this')
    offset: int = Field(0, ge=0, le=100000)


@capability('list_visits', scope='analytics:read', title='List visits')
def list_visits(ctx, args: Visits):
    """Single visits, newest first, 50 at a time: source, landing and exit page, pages, reading time, furthest stage and
    conversion. No personal details."""
    q = {**args.query(), 'offset': args.offset}
    if args.reached_stage is not None:
        q['stage'] = args.reached_stage
    if args.stopped_at is not None:
        q['stopped'] = args.stopped_at
    return ctx.call(JourneyVisitsView, query=q)


class Visit(Args):
    sid: str = Field(pattern=r'^[a-f0-9]{32}$', description='sid from list_visits')


@capability('get_visit', scope='analytics:read', title='One visit step by step')
def get_visit(ctx, args: Visit):
    """One visit as a timeline in plain words: each step's `text` says what the person did (the words of the button,
    tab or link they clicked and its section, the question they opened, the form fields they filled and the one they
    stopped at); `stopped` says where and how the visit ended; `stages` says what each stage means and which step got
    the visit there; the visit's town. Their other visits only when they accepted analytics cookies."""
    data = ctx.call(JourneyVisitDetailView, sid=args.sid)
    data.pop('contactId', None)  # contacts stay with staff (R33)
    return data


@capability('get_live_visitors', scope='analytics:read', title='Who is on the site now')
def get_live_visitors(ctx, args: Args):
    """Visits active in the last 5 minutes, the pages open now, where they came from, and the latest steps."""
    return ctx.call(JourneyLiveView)


class Matcher(Args):
    event: str | None = Field(None, max_length=40, description='page_view, cta_click, form_start, generate_lead, … (list_funnels names them)')
    path: str | None = Field(None, max_length=200, pattern=r'^/')
    pathPrefix: str | None = Field(None, max_length=200, pattern=r'^/')
    pageType: str | None = Field(None, max_length=20, description='home, service, article, entry, index, contact, product, …')
    intentPage: bool | None = Field(None, description='Any page of an offering in the tracking plan')
    form: str | None = Field(None, max_length=60)
    block: str | None = Field(None, max_length=80)
    conversion: str | None = Field(None, max_length=60, description='A conversion id of the tracking plan')


class Step(Args):
    label: str = Field(max_length=60)
    any: list[Matcher] = Field(min_length=1, max_length=6, description='The step is reached when any of these happens')


class SaveFunnel(Args):
    funnel_id: int | None = Field(None, ge=1, description='Change this funnel; leave out to create a new one')
    label: str = Field(max_length=100)
    steps: list[Step] = Field(min_length=2, max_length=10)
    scope: Literal['session', 'visitor'] = Field('session', description='Within one visit, or across a visitor’s visits (needs cookie consent)')
    window_days: int = Field(7, ge=1, le=90)


@capability('save_funnel', scope='analytics:manage', title='Create or change a funnel', risk=WRITE)
def save_funnel(ctx, args: SaveFunnel):
    """Create a funnel or change one. Only the report changes: nothing on the website or in the data. A changed automatic
    funnel is no longer rebuilt from the site."""
    data = {'label': args.label, 'steps': [s.model_dump(exclude_none=True) for s in args.steps], 'scope': args.scope,
            'windowDays': args.window_days}
    if args.funnel_id:
        saved = ctx.call(JourneyFunnelDetailView, method='PUT', data=data, pk=args.funnel_id)
        return Outcome(data=saved, resource=f'funnel:{saved["id"]}', recovery='Call save_funnel again with the earlier steps (list_funnels showed them).')
    saved = ctx.call(JourneyFunnelsView, method='POST', data=data)
    return Outcome(data=saved, resource=f'funnel:{saved["id"]}', recovery='Staff can delete it in Site tools, Journeys, Funnels.')


@capability('rebuild_funnels', scope='analytics:manage', title='Rebuild funnels from the site', risk=WRITE)
def rebuild_funnels(ctx, args: Args):
    """Build the automatic funnels again from the business as it is now (forms, offerings, articles, shop). Funnels a
    person changed stay as they are."""
    done = ctx.call(JourneyFunnelSuggestView, method='POST')
    return Outcome(data=done, resource='funnels', recovery='Automatic funnels follow the site; changed ones are kept.')
