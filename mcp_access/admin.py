"""Read-only views of what assistants did. OAuth Toolkit registers its own models."""
from django.contrib import admin

from .models import McpApproval, McpCall, McpJob


class ReadOnly(admin.ModelAdmin):
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False


@admin.register(McpCall)
class McpCallAdmin(ReadOnly):
    list_display = ('created_at', 'user', 'client_name', 'tool', 'status', 'error_code', 'resource')
    list_filter = ('risk', 'status', 'tool')


@admin.register(McpApproval)
class McpApprovalAdmin(ReadOnly):
    list_display = ('created_at', 'user', 'summary', 'status', 'decided_by')
    list_filter = ('status', 'tool')


@admin.register(McpJob)
class McpJobAdmin(ReadOnly):
    list_display = ('created_at', 'user', 'client_name', 'title', 'status', 'reason')
    list_filter = ('status', 'kind')
