"""Three audiences: our MCP container (service_*), a client's browser window (OAuth), and staff (pages)."""
import hashlib
import json
import logging
import uuid
from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.views import LoginView
from django.core.cache import cache
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import F
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.utils.module_loading import import_string
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods, require_POST
from oauth2_provider.models import get_access_token_model, get_refresh_token_model
from oauth2_provider.views import AuthorizationView

from api import brand
from api.models import BrandFact

from . import gateway, jobs, registry, tokens
from .conf import FRAMEWORK_VERSION, is_our_resource
from .context import Context
from .models import LISTED, McpApproval, McpCall, McpControl, McpJob, McpUpload
from .results import Result, ToolError

log = logging.getLogger('mcp')
MAX_BODY = 1024 * 1024


# ---------------------------------------------------------------- for the MCP container

def service(view):
    @csrf_exempt
    @never_cache
    @require_POST
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not tokens.is_service(request):
            return JsonResponse({'error': 'unauthorised'}, status=401)
        if len(request.body) > MAX_BODY:
            return JsonResponse({'error': 'too_large'}, status=413)
        try:
            body = json.loads(request.body or b'{}')
        except ValueError:
            body = None
        if not isinstance(body, dict):
            return JsonResponse({'error': 'invalid_json'}, status=400)
        return view(request, body, *args, **kwargs)
    return wrapped


@service
def introspect(request, body):
    token = tokens.find_token(body.get('token'))
    if token is None:
        return JsonResponse({'active': False})
    return JsonResponse({'active': True, 'sub': str(token.user_id), 'client_id': token.application.client_id if token.application else '',
                         'scopes': sorted(tokens.token_scopes(token)), 'exp': int(token.expires.timestamp()), 'aud': settings.MCP_PUBLIC_URL})


@service
def catalogue(request, body):
    token = tokens.find_token(body.get('token'))
    if token is None:
        return JsonResponse({'error': 'unauthorised'}, status=403)
    tools = [c.manifest() for c in gateway.allowed(tokens.token_scopes(token))]
    if body.get('listed') is True:  # apps keep a copy of the list, sometimes for weeks: `manage.py mcp status` shows when each one last asked
        McpCall.objects.create(request_id=uuid.uuid4(), user=token.user, client_name=tokens.client_name(token), tool=LISTED, risk=registry.READ,
                               status='completed', resource=f'{len(tools)} tools')
        log.info('mcp tools/list client=%s tools=%s', tokens.client_name(token), len(tools))
    return JsonResponse({'project': settings.MCP_PROJECT, 'version': FRAMEWORK_VERSION, 'output_schema': Result.model_json_schema(mode='serialization'), 'tools': tools})


@service
def delegate(request, body):
    token = tokens.find_token(body.get('token'))
    if token is None:
        return JsonResponse({'error': 'unauthorised'}, status=403)
    if not isinstance(body.get('tool'), str) or not isinstance(body.get('arguments'), dict):
        return JsonResponse({'error': 'invalid_request'}, status=400)
    return JsonResponse({'assertion': tokens.delegate(token, body['tool'], body['arguments'])})


@service
def run_tool(request, body, name):
    if not isinstance(body.get('arguments'), dict):
        return JsonResponse({'error': 'invalid_request'}, status=400)
    return JsonResponse(gateway.invoke(name, body['arguments'], body.get('assertion')))


# ---------------------------------------------------------------- signing in and consent

class StaffForm(AuthenticationForm):
    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.is_staff:
            raise ValidationError('This page is for staff accounts.', code='not_staff')
        if settings.MCP_LOGIN_CHECK:
            problem = import_string(settings.MCP_LOGIN_CHECK)(user)
            if problem:
                raise ValidationError(problem, code='refused')


class StaffLogin(LoginView):
    template_name = 'mcp_access/login.html'
    authentication_form = StaffForm
    LIMIT, WINDOW = 10, 900

    def _keys(self):
        ip = self.request.META.get('HTTP_X_REAL_IP') or self.request.META.get('REMOTE_ADDR') or ''
        name = self.request.POST.get('username', '').strip().lower()
        return ['mcp-login:' + hashlib.sha256(v.encode()).hexdigest() for v in (f'ip:{ip}', f'name:{name}')]

    def post(self, request, *args, **kwargs):
        if any(cache.get(k, 0) >= self.LIMIT for k in self._keys()):
            return HttpResponse('Too many attempts. Try again in 15 minutes.', status=429, content_type='text/plain')
        return super().post(request, *args, **kwargs)

    def form_invalid(self, form):
        for key in self._keys():
            if not cache.add(key, 1, self.WINDOW):
                try:
                    cache.incr(key)
                except ValueError:
                    pass
        return super().form_invalid(form)


@method_decorator(never_cache, name='dispatch')
class Consent(AuthorizationView):
    """Staff only, for this MCP address only, and staff choose which permissions to give."""
    template_name = 'mcp_access/consent.html'
    login_url = 'mcp-login'

    def dispatch(self, request, *args, **kwargs):
        if not tokens.is_on():
            return page(request, 'mcp_access/message.html', {'title': 'AI access is switched off'}, status=503)
        if request.user.is_authenticated and not request.user.is_staff:
            return page(request, 'mcp_access/message.html', {'title': 'Staff only', 'text': 'Sign in with a staff account to connect an AI assistant.'}, status=403)
        source = request.POST.get('resource', '').split() if request.method == 'POST' else request.GET.getlist('resource')
        if request.user.is_authenticated and not (source and all(is_our_resource(r) for r in source)):
            return page(request, 'mcp_access/message.html', {'title': 'This request is not for this website', 'text': f'The app must ask for access to {settings.MCP_PUBLIC_URL}.'}, status=400)
        given = request.POST if request.method == 'POST' else request.GET
        if request.user.is_authenticated and not (given.get('code_challenge') and given.get('code_challenge_method') == 'S256'):
            return page(request, 'mcp_access/message.html', {'title': 'This app does not support secure sign-in', 'text': 'It must use PKCE with S256.'}, status=400)
        return super().dispatch(request, *args, **kwargs)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        if self.request.method == 'POST':
            data = kwargs['data'].copy()
            useful = {*gateway.open_scopes(), 'offline_access'}
            data['scope'] = ' '.join(s for s in ' '.join(data.getlist('scope')).split() if s in useful)  # the ticked permissions
            kwargs['data'] = data
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        used = gateway.open_scopes()    # a permission whose tools are all closed is not asked for, so nobody gives it away unasked
        context['choices'] = [{'scope': s, 'text': settings.MCP_SCOPES[s], 'risky': not s.endswith(':read')}
                              for s in kwargs.get('scopes', []) if s in used]
        context['stay_connected'] = 'offline_access' in kwargs.get('scopes', [])
        context['project'] = settings.MCP_PROJECT
        return context


# ---------------------------------------------------------------- staff pages

def staff(view):
    @wraps(view)
    @never_cache
    @login_required(login_url='mcp-login')
    def wrapped(request, *args, **kwargs):
        if not (request.user.is_active and request.user.is_staff):
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return wrapped


def page(request, template, context, status=200):
    response = render(request, template, {'project': settings.MCP_PROJECT, **context}, status=status)
    response['Referrer-Policy'] = 'same-origin'
    response['X-Frame-Options'] = 'DENY'
    return response


@staff
def approval(request, pk):
    row = get_object_or_404(McpApproval.objects.select_related('user'), pk=pk)
    if not gateway.may_decide(request.user, row) and row.user_id != request.user.pk:
        raise Http404
    decide = gateway.may_decide(request.user, row)
    if request.method == 'POST':
        choice = {'approve': row.Status.APPROVED, 'reject': row.Status.REJECTED}.get(request.POST.get('decision'))
        if not decide or choice is None:
            raise PermissionDenied
        changed = McpApproval.objects.filter(pk=pk, status=row.Status.PENDING, expires_at__gt=timezone.now()).update(
            status=choice, decided_by=request.user, decided_at=timezone.now())
        if not changed:
            messages.error(request, 'This request was already decided or has expired.')
        return redirect('mcp-approval', pk=pk)
    cap = registry.capabilities().get(row.tool)
    return page(request, 'mcp_access/approval.html', {'row': row, 'state': gateway.current_status(row), 'decide': decide, 'title_text': cap.title if cap else row.tool})


@staff
def approvals(request):
    rows = [r for r in McpApproval.objects.select_related('user')[:200] if r.user_id == request.user.pk or gateway.may_decide(request.user, r)]
    for r in rows:
        r.state = gateway.current_status(r)
    return page(request, 'mcp_access/approvals.html', {'rows': rows[:50]})


@staff
def brand_facts(request):
    """A person approves what may be said about the business, many at once and without an assistant."""
    if not request.user.is_superuser:
        raise PermissionDenied
    if request.method == 'POST':
        done, refused = 0, []
        for key, decision in request.POST.items():
            pk = key.removeprefix('fact-')
            if key != pk and pk.isdigit() and decision in ('approved', 'rejected', 'retired'):
                try:
                    brand.decide(request.user, int(pk), decision)
                    done += 1
                except (BrandFact.DoesNotExist, ValueError) as exc:
                    refused.append(str(exc))
        text = ' '.join((request.POST.get('text') or '').split())
        if len(text) >= 5 and request.POST.get('kind') in BrandFact.Kind.values:     # a superuser's own sentence is approved by writing it
            row, new = brand.propose(request.user, request.POST['kind'], text[:500], request.POST.get('topic', '')[:80], 'Written by ' + str(request.user))
            if row.status != BrandFact.Status.APPROVED:
                brand.decide(request.user, row.pk, BrandFact.Status.APPROVED)
                done += 1
        messages.success(request, f'Saved: {done}.' + (f' Not possible: {" ".join(refused)}' if refused else ''))
        return redirect('mcp-brand')
    rows = BrandFact.objects.exclude(status__in=('rejected', 'retired'))
    return page(request, 'mcp_access/brand.html', {'waiting': rows.filter(status='proposed'), 'approved': rows.filter(status='approved'), 'kinds': BrandFact.Kind.choices})


@staff
def tools(request):
    """Which tools are open on this server, for every connection. With `only_listed`, what a release adds stays closed until it is ticked here."""
    if not request.user.is_superuser:
        raise PermissionDenied
    existing = registry.capabilities()
    if request.method == 'POST':
        if request.POST.get('mode') not in ('listed', 'all'):   # half a form must not open or close anything
            raise PermissionDenied
        with transaction.atomic():
            McpControl.objects.get_or_create(pk=1)
            control = McpControl.objects.select_for_update().get(pk=1)
            before = {n for n in existing if control.allows(n)}
            control.decide(request.POST.getlist('tool'), list(existing), request.POST['mode'] == 'listed')
            control.updated_by = request.user
            control.save(update_fields=['disabled_tools', 'only_listed', 'open_tools', 'known_tools', 'updated_by', 'updated_at'])
        after = {n for n in existing if control.allows(n)}
        log.info('mcp tools user=%s only_listed=%s opened=%s closed=%s', request.user.pk, control.only_listed, sorted(after - before), sorted(before - after))
        messages.success(request, f'Saved. {len(after)} of {len(existing)} tools are open.')
        return redirect('mcp-tools')
    control, groups = McpControl.load(), {}
    for c in existing.values():
        groups.setdefault(c.scope, []).append({'name': c.name, 'title': c.title, 'risk': c.risk, 'open': control.allows(c.name), 'new': bool(control.known_tools) and c.name not in control.known_tools})
    return page(request, 'mcp_access/tools.html', {'control': control, 'open': sum(control.allows(n) for n in existing), 'all': len(existing),
                                                   'groups': [{'text': settings.MCP_SCOPES[s], 'scope': s, 'tools': t} for s, t in sorted(groups.items())]})


@staff
def connections(request):
    """Who is connected, how to connect, and the off switches."""
    control, boss = McpControl.load(), request.user.is_superuser
    if request.method == 'POST':
        action = request.POST.get('action')
        with transaction.atomic():
            if action == 'disconnect-me':
                tokens.revoke_user(request.user)
            elif action in ('off', 'on') and boss:
                control.enabled, control.updated_by = action == 'on', request.user
                control.save()
            elif action == 'stop-job':
                job = get_object_or_404(McpJob, pk=request.POST.get('job'), **({} if boss else {'user': request.user}))
                try:
                    jobs.cancel(job, 'Stopped by staff.')
                except ToolError as exc:
                    messages.error(request, exc.message)
                    return redirect('mcp-connections')
            else:
                raise PermissionDenied
        messages.success(request, 'Saved.')
        return redirect('mcp-connections')
    live = get_refresh_token_model().objects.filter(revoked__isnull=True).select_related('user', 'application')
    if not boss:
        live = live.filter(user=request.user)
    return page(request, 'mcp_access/connections.html', {
        'control': control, 'boss': boss, 'configured': settings.MCP_ENABLED, 'address': settings.MCP_PUBLIC_URL, 'connections': live.order_by('-created')[:50],
        'jobs': McpJob.objects.filter(status__in=(*McpJob.OPEN, McpJob.Status.PAUSED), **({} if boss else {'user': request.user})).select_related('user')[:50],
        'calls': McpCall.objects.filter(**({} if boss else {'user': request.user})).exclude(tool=LISTED).select_related('user')[:30],
        'active': get_access_token_model().objects.filter(user=request.user, expires__gt=timezone.now()).exists()})


@csrf_exempt  # the link itself is the credential: long, random, 15 minutes, one use, and it sends no cookie-based action
@never_cache
@require_http_methods(['GET', 'POST'])
def upload(request, token):
    """Send images: from a browser, or `curl -F image=@photo.jpg <link>` from a coding client."""
    from api.views import UploadedImageViewSet
    wants_json = request.method == 'POST' and 'text/html' not in request.META.get('HTTP_ACCEPT', '')

    def answer(status, **data):
        return JsonResponse(data, status=status) if wants_json else page(request, 'mcp_access/upload.html', data, status=status)

    row = McpUpload.objects.select_related('user').filter(token_hash=hashlib.sha256(token.encode()).hexdigest()).first()
    if row is None or row.remaining < 1 or row.expires_at <= timezone.now() or not (row.user.is_active and row.user.is_staff) or not tokens.is_on():
        return answer(410, error='This upload link was used or has expired. Ask for a new one.')
    again = {'ready': True, 'left': row.remaining, **({} if wants_json else {'row': row})}
    if request.method == 'GET':
        return answer(200, **again)
    images = request.FILES.getlist('image')
    if not images:
        return answer(400, error='Choose an image.', **again)
    # Taken before saving, so two requests at once can never use the link more often than it allows.
    if not McpUpload.objects.filter(pk=row.pk, remaining__gte=len(images)).update(remaining=F('remaining') - len(images), used_at=timezone.now()):
        return answer(400, error=f'This link accepts {row.remaining} more image{"s" if row.remaining != 1 else ""}.', **again)
    saved, refused = [], []
    for image in images:
        try:
            one = Context(row.user).call(UploadedImageViewSet, method='POST', data={'category': row.category, 'alt_text': row.alt_text}, files={'image': image})
            saved.append({'id': one['id'], 'url': one.get('image')})
        except ToolError as exc:
            refused.append({'file': image.name[:100], 'error': exc.message, 'details': exc.fields})
    if refused:  # let them pick another file for these
        McpUpload.objects.filter(pk=row.pk).update(remaining=F('remaining') + len(refused))
    row.refresh_from_db()
    McpUpload.objects.filter(pk=row.pk).update(result=[*(row.result or []), *saved])
    again['left'] = row.remaining
    if not saved:
        return answer(400, error=refused[0]['error'], details=refused[0]['details'], **again)
    return answer(201, done=True, images=saved, image=saved[0], refused=refused, **again)
