from django.apps import AppConfig


class McpAccessConfig(AppConfig):
    name = 'mcp_access'
    default_auto_field = 'django.db.models.BigAutoField'
    verbose_name = 'AI access (MCP)'

    def ready(self):
        from . import checks  # noqa: F401
