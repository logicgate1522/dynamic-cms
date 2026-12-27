"""manage.py mcp status|apps|tools|coverage|pictures|on|off|lock|disconnect <username>|cleanup — for the server's operator."""
import json
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from mcp_access import clients, jobs, registry, tokens
from mcp_access.conf import FRAMEWORK_VERSION
from mcp_access.models import LISTED, McpCall, McpControl, McpJob, McpOnce, McpUpload


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument('action', choices=['status', 'apps', 'tools', 'coverage', 'pictures', 'on', 'off', 'lock', 'disconnect', 'cleanup'])
        parser.add_argument('username', nargs='?')
        parser.add_argument('--json', action='store_true')
        parser.add_argument('--days', type=int, default=365, help='cleanup: how long to keep the activity log')

    def handle(self, *args, action, username, json: bool, days, **options):
        return getattr(self, action)(username=username, as_json=json, days=days)

    def status(self, **_):
        control = McpControl.load()
        self.stdout.write(f'{settings.MCP_PROJECT}, framework {FRAMEWORK_VERSION}: {"on" if tokens.is_on() else "OFF"} '
                          f'(MCP_ENABLED={int(settings.MCP_ENABLED)}, switch={"on" if control.enabled else "off"})')
        self.stdout.write(f'Connect to {settings.MCP_PUBLIC_URL}\nSign-in  {settings.MCP_ISSUER_URL}\nTools    {len(registry.capabilities())}')
        existing = list(registry.capabilities())
        closed = [n for n in existing if not control.allows(n)]
        new = [n for n in closed if control.known_tools and n not in control.known_tools]
        self.stdout.write(f'Open     {len(existing) - len(closed)}, closed {len(closed)}; a new tool is {"closed until a person opens it" if control.only_listed else "OPEN at once"} (/mcp-admin/tools/)'
                          + (f'\nNew, closed: {", ".join(new)}' if new else ''))
        open_ = McpJob.objects.filter(status__in=McpJob.OPEN).count()
        self.stdout.write(f'Jobs     {open_} open, worker {"running" if jobs.worker_alive() else "NOT running (manage.py mcp_worker)"}')
        latest = {}
        for c in McpCall.objects.filter(tool=LISTED).order_by('pk')[:]:
            latest[c.client_name, c.user_id] = c
        for c in sorted(latest.values(), key=lambda c: c.pk, reverse=True)[:20]:
            self.stdout.write(f'{c.client_name[:40]} last asked for the list of tools on {c.created_at:%d %b %H:%M} UTC and got {c.resource}')
        refused = {}
        for c in McpCall.objects.filter(resource__startswith='file-host:').order_by('pk'):
            if c.resource[10:] not in settings.MCP_FILE_HOSTS:
                refused[c.resource[10:]] = c
        for host, c in list(refused.items())[-10:]:
            self.stdout.write(f'Picture refused on {c.created_at:%d %b %H:%M} UTC: {c.client_name[:40]} keeps it at {host}. MCP_GUIDE.md, "A new file host"')

    def apps(self, **_):
        """Would ChatGPT and Claude be let in with what they publish today? Reads their public documents, changes nothing."""
        refused = 0
        for name, url in clients.APPS.items():
            why = clients.why_refused(url)
            refused += bool(why)
            self.stdout.write(f'{"REFUSED" if why else "ok     "} {name}{": " + why if why else ""}')
        if refused:
            raise CommandError(f'{refused} of {len(clients.APPS)} apps cannot connect. See mcp_access/clients.py.')

    def tools(self, as_json, **_):
        rows = [c.manifest() for c in registry.capabilities().values()]
        if as_json:
            return self.stdout.write(json.dumps(rows, indent=1))
        self.stdout.write('| Tool | What it does | Permission | Risk |\n|---|---|---|---|')
        for r in sorted(rows, key=lambda r: (r['group'], r['name'])):
            self.stdout.write(f'| `{r["name"]}` | {r["title"]} | `{r["scope"]}` | {r["risk"]} |')

    def coverage(self, as_json, **_):
        from mcp_access import coverage
        rows = coverage.matrix()
        if as_json:
            return self.stdout.write(json.dumps(rows, indent=1))
        self.stdout.write('| Part of the application | AI tools | What stays with staff, and why |\n|---|---|---|')
        for r in rows:
            self.stdout.write(f"| `{r['route']}` | {', '.join(f'`{t}`' for t in r['tools']) or '–'} | {'**UNDECIDED**' if r['undecided'] else r['reason'] or r['partly']} |")
        open_ = sum(r['undecided'] for r in rows)
        partly = sum(bool(r['tools'] and r['partly']) for r in rows)
        covered = sum(bool(r['tools']) and not r['undecided'] for r in rows)
        self.stdout.write(f'\n{covered} routes covered ({partly} of them partly), {len(rows) - covered - open_} left out with a reason, {open_} undecided.')

    def _switch(self, on):
        control = McpControl.load()
        control.enabled = on
        control.save()
        self.status()

    def lock(self, **_):
        """Keep open what is open now, and close everything a release adds from here on."""
        control, existing = McpControl.load(), list(registry.capabilities())
        control.decide([n for n in existing if control.allows(n)], existing, True)
        control.save()
        self.status()

    def on(self, **_): self._switch(True)
    def off(self, **_): self._switch(False)

    def disconnect(self, username, **_):
        User = get_user_model()
        user = User.objects.filter(**{User.USERNAME_FIELD: username}).first() if username else None
        if user is None:
            raise CommandError('Give the username of the person to disconnect.')
        tokens.revoke_user(user)
        self.stdout.write(f'Disconnected every AI connection of {username}. Their website sign-in still works.')

    def cleanup(self, days, **_):
        now = timezone.now()
        old = McpCall.objects.filter(created_at__lt=now - timedelta(days=days)).delete()[0]
        McpUpload.objects.filter(expires_at__lt=now - timedelta(days=1)).delete()
        McpOnce.objects.filter(created_at__lt=now - timedelta(days=30), result__isnull=False).delete()
        jobs.cleanup()
        call_command('cleartokens')
        self.stdout.write(f'Removed {old} old activity rows and expired tokens. Approvals are kept.')
