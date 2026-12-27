"""Rows the MCP boundary needs. No business data lives here."""
import uuid

from django.conf import settings
from django.db import models


class McpControl(models.Model):
    """One row (pk=1): switch AI access off without touching the website or a deploy."""
    enabled = models.BooleanField(default=True)
    disabled_tools = models.JSONField(default=list, blank=True)     # closed, whatever else is said
    only_listed = models.BooleanField(default=False, db_default=False)                # True: only open_tools are open, so a tool that a release adds is closed
    open_tools = models.JSONField(default=list, blank=True, db_default=[])
    known_tools = models.JSONField(default=list, blank=True, db_default=[])        # what there was when a person last decided; the rest is shown as new
    jobs_seen_at = models.DateTimeField(null=True, blank=True, editable=False)  # the worker for long jobs was here
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')

    @classmethod
    def load(cls):
        return cls.objects.filter(pk=1).first() or cls(pk=1)

    def allows(self, tool):
        """The one answer to "is this tool open here?", for lists, calls, approvals and jobs."""
        return tool not in self.disabled_tools and (not self.only_listed or tool in self.open_tools)

    def decide(self, ticked, existing, only_listed):
        """A person's choice for all tools at once. Not ticked is closed, also a tool the form did not know yet."""
        ticked, gone = set(ticked) & set(existing), [t for t in self.disabled_tools if t not in existing]
        self.only_listed, self.known_tools, self.open_tools = only_listed, sorted(existing), sorted(ticked)
        self.disabled_tools = gone if only_listed else sorted({*gone, *(set(existing) - ticked)})

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)


class McpApproval(models.Model):
    """One sensitive action, waiting for a person. The stored arguments are exactly what will run."""
    class Status(models.TextChoices):
        PENDING = 'pending', 'Waiting for approval'
        APPROVED = 'approved', 'Approved'
        REJECTED = 'rejected', 'Rejected'
        RUNNING = 'running', 'Running'
        DONE = 'done', 'Done'
        FAILED = 'failed', 'Failed'
        STALE = 'stale', 'Out of date'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tool = models.CharField(max_length=80)
    arguments = models.JSONField()
    state_hash = models.CharField(max_length=64)
    summary = models.TextField()
    changes = models.JSONField(default=list)
    warnings = models.JSONField(default=list)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='mcp_approvals')
    client_name = models.CharField(max_length=200, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    decided_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField()
    result = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class McpOnce(models.Model):
    """A write that must not happen twice. Saved BEFORE it runs, so a crash leaves a trace, not a silent retry."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='+')
    tool = models.CharField(max_length=80)
    key = models.CharField(max_length=100)
    arguments_hash = models.CharField(max_length=64)
    result = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['user', 'tool', 'key'], name='mcp_once_user_tool_key')]


LISTED = 'tools/list'  # not a tool: an app fetched the list of tools


class McpCall(models.Model):
    """Every tool call. `request_id` is the delegation's id: unique, so a delegation works once."""
    request_id = models.UUIDField(unique=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='+')
    client_name = models.CharField(max_length=200, blank=True)
    tool = models.CharField(max_length=80, db_index=True)
    risk = models.CharField(max_length=12)
    status = models.CharField(max_length=24, default='started')
    error_code = models.CharField(max_length=40, blank=True)
    arguments = models.JSONField(default=dict)
    resource = models.CharField(max_length=200, blank=True)
    approval = models.ForeignKey(McpApproval, null=True, blank=True, on_delete=models.SET_NULL, related_name='calls')
    duration_ms = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at', '-id']


class McpUpload(models.Model):
    """A short-lived link that lets a person (or a coding client) send as many images as it was made for."""
    token_hash = models.CharField(max_length=64, unique=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='+')
    alt_text = models.CharField(max_length=255, blank=True)
    category = models.CharField(max_length=60, default='general')
    remaining = models.PositiveSmallIntegerField(default=1)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    result = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class McpJob(models.Model):
    """Work that takes longer than one answer: a fixed list of tool calls, made one by one by `manage.py mcp_worker` (jobs.py)."""
    class Status(models.TextChoices):
        PLANNED = 'planned', 'Planned, not started'
        RUNNING = 'running', 'Running'
        WAITING = 'waiting', 'Waiting for approval'
        PAUSED = 'paused', 'Needs a decision'
        DONE = 'done', 'Done'
        CANCELLED = 'cancelled', 'Cancelled'
        STOPPED = 'stopped', 'Stopped'
    OPEN = (Status.RUNNING, Status.WAITING)

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    kind = models.CharField(max_length=64)
    title = models.CharField(max_length=200)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='+')
    client_name = models.CharField(max_length=200, blank=True)
    # The connection that pressed start, and what it was allowed. Asked again before every step.
    scopes = models.JSONField(default=list)
    family = models.UUIDField(null=True)
    token_id = models.BigIntegerField(null=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PLANNED)
    reason = models.TextField(blank=True)
    # The worker that has it now. Every later change by a worker requires that it still does.
    worker = models.UUIDField(null=True)
    lease_until = models.DateTimeField(null=True)
    next_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True)
    deadline = models.DateTimeField(null=True)
    finished_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['status', 'next_at'], name='mcp_job_due')]


class McpJobStep(models.Model):
    class Status(models.TextChoices):
        READY = 'ready', 'Not yet'
        RUNNING = 'running', 'Running'
        ASKED = 'asked', 'Waiting for approval'
        DONE = 'done', 'Done'
        FAILED = 'failed', 'Not done'
        UNCLEAR = 'unclear', 'Unclear'
        SKIPPED = 'skipped', 'Skipped'

    job = models.ForeignKey(McpJob, on_delete=models.CASCADE, related_name='steps')
    number = models.PositiveSmallIntegerField()
    title = models.CharField(max_length=300)
    tool = models.CharField(max_length=80)
    arguments = models.JSONField(default=dict)
    state_hash = models.CharField(max_length=64, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.READY)
    # Saved before the call and unique in McpCall: whatever happens to the worker, this call cannot be made a second time.
    request_id = models.UUIDField(null=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    approval = models.ForeignKey(McpApproval, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    result = models.JSONField(null=True, blank=True)
    note = models.TextField(blank=True)

    class Meta:
        ordering = ['number']
        constraints = [models.UniqueConstraint(fields=['job', 'number'], name='mcp_job_step_number')]
