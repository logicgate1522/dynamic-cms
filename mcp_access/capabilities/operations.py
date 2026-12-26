"""Form inbox, tracking health, settings and launch readiness."""
from pydantic import Field, model_validator

from api.collection_views import LaunchCheckView
from api.models import FormSubmission
from api.tracking_views import TrackingOverviewView, TrackingPlanView
from api.views import FormListView, FormSubmissionDetailView, SiteSettingsView

from ..registry import SENSITIVE, WRITE, Args, capability
from ..results import Outcome, Preview, ToolError
from ..tokens import digest
from .content import changes_between


@capability('list_forms', scope='forms:read', title='List forms')
def list_forms(ctx, args: Args):
    """The website's forms, with how many messages each has and how many are unread."""
    return ctx.call(FormListView)


class Inbox(Args):
    form: str = Field(max_length=100, pattern=r'^[-\w]+$', description='name from list_forms')
    unread_only: bool = False
    page: int = Field(1, ge=1, le=1000)


@capability('list_form_messages', scope='forms:read', title='Read form messages', untrusted=True)
def list_form_messages(ctx, args: Inbox):
    """Messages visitors sent through one form, newest first, 20 at a time. They hold personal details: show only what the user needs."""
    rows = FormSubmission.objects.filter(form_name=args.form, is_spam=False, is_test=False, **({'is_read': False} if args.unread_only else {}))
    start = (args.page - 1) * 20
    # Only what the visitor wrote. Device, network and tracking details stay in the admin.
    return {'total': rows.count(), 'page': args.page, 'messages': list(rows.values('id', 'created_at', 'is_read', 'data')[start:start + 20])}


class Mark(Args):
    form: str = Field(max_length=100, pattern=r'^[-\w]+$')
    message_id: int = Field(ge=1)
    is_read: bool | None = None
    is_spam: bool | None = None


@capability('mark_form_message', scope='forms:manage', title='Mark a form message', risk=WRITE)
def mark_form_message(ctx, args: Mark):
    """Mark one form message as read, unread, spam or not spam."""
    patch = args.model_dump(include={'is_read', 'is_spam'}, exclude_none=True)
    if not patch:
        raise ToolError('invalid_input', 'Say what to mark: is_read or is_spam.')
    done = ctx.call(FormSubmissionDetailView, method='PATCH', data=patch, name=args.form, pk=args.message_id)
    return Outcome(data={'id': done['id'], 'is_read': done['is_read'], 'is_spam': done['is_spam']}, resource=f'form:{args.form}#{args.message_id}', recovery='Call it again with the opposite value.')


@capability('get_tracking_health', scope='tracking:read', title='Tracking health')
def get_tracking_health(ctx, args: Args):
    """Whether the website's conversion tracking works: recent events, connected tools and open problems."""
    return ctx.call(TrackingOverviewView)


@capability('get_tracking_plan', scope='tracking:read', title='Tracking plan')
def get_tracking_plan(ctx, args: Args):
    """What the website measures (conversions, stages, audiences) and whether the plan is out of date."""
    return ctx.call(TrackingPlanView)


@capability('check_launch_readiness', scope='settings:read', title='Launch check')
def check_launch_readiness(ctx, args: Args):
    """What still blocks or endangers a public launch, with what to do about each point."""
    return ctx.call(LaunchCheckView)


@capability('get_site_settings', scope='settings:read', title='Read site settings')
def get_site_settings(ctx, args: Args):
    """Business details, search defaults and other site settings. Custom code and private contact settings are left out."""
    data = ctx.call(SiteSettingsView) or {}
    data.pop('contacts', None)
    if isinstance(data.get('analytics'), dict):
        data['analytics'] = {k: v for k, v in data['analytics'].items() if k not in ('plan', 'customHead', 'customBodyStart', 'customBodyEnd')}
    return data


class Business(Args):
    """Fixed fields on purpose: settings also hold raw page code and search blocking, which an AI must not reach."""
    business_name: str | None = Field(None, min_length=2, max_length=120)
    legal_name: str | None = Field(None, max_length=200)
    description: str | None = Field(None, max_length=600)
    phone: str | None = Field(None, max_length=40, pattern=r'^[+()\d\s.-]*$')
    email: str | None = Field(None, max_length=200, pattern=r'^[^@\s]+@[^@\s]+\.[^@\s]+$')
    social_links: list[str] | None = Field(None, max_length=20, description='The complete new list of https:// profile links')
    default_search_title: str | None = Field(None, max_length=120)
    default_search_description: str | None = Field(None, max_length=320)

    @model_validator(mode='after')
    def check(self):
        if not self.model_fields_set:
            raise ValueError('Give at least one field to change.')
        if any(not u.startswith('https://') for u in self.social_links or []):
            raise ValueError('Social links must start with https://.')
        return self


PLACES = {'business_name': ('organization', 'name'), 'legal_name': ('organization', 'legalName'), 'description': ('organization', 'description'),
          'phone': ('contact', 'phone'), 'email': ('contact', 'email'), 'social_links': ('organization', 'sameAs'),
          'default_search_title': ('seoDefaults', 'defaultTitle'), 'default_search_description': ('seoDefaults', 'defaultDescription')}


def _patch(args):
    out = {}
    for field in args.model_fields_set:
        if getattr(args, field) is not None:
            group, key = PLACES[field]
            out.setdefault(group, {})[key] = getattr(args, field)
    return out


def _settings_preview(ctx, args):
    current, patch = ctx.call(SiteSettingsView) or {}, _patch(args)
    before = {g: {k: (current.get(g) or {}).get(k) for k in v} for g, v in patch.items()}
    changes = changes_between(before, patch)
    if not changes:
        raise ToolError('conflict', 'These settings already have these values.')
    return Preview(summary='Change the business details shown across the website and to search engines.', changes=changes,
                   warnings=['This is live at once and has no history: the values under "Now" are the only record.'], state=digest(before))


@capability('update_business_details', scope='settings:manage', title='Change business details', risk=SENSITIVE, preview=_settings_preview)
def update_business_details(ctx, args: Business):
    """Change the business name, contact details, social links or default search text of the whole website."""
    before = _settings_preview(ctx, args).changes
    ctx.call(SiteSettingsView, method='PATCH', data=_patch(args))
    return Outcome(data={'saved': True}, resource='settings:site', changes=before, recovery='Set the earlier values again.')
