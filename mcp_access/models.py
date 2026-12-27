"""Rows the MCP boundary needs. No business data lives here."""
import uuid

from django.conf import settings
from django.db import models


class McpControl(models.Model):
    """One row (pk=1): switch AI access off without touching the website or a deploy."""
    enabled = models.BooleanField(default=True)
    disabled_tools = models.JSONField(default=list, blank=True)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')

    @classmethod
    def load(cls):
        return cls.objects.filter(pk=1).first() or cls(pk=1)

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
