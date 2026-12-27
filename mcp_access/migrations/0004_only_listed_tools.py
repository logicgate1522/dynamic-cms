from django.conf import settings
from django.db import migrations, models

# The framework's tools before this release. A project that had closed some of them keeps exactly the others open. The project names its
# own tools of before in MCP_TOOLS_BEFORE_THE_LIST. Whatever a release adds stays closed there until a person opens it on /mcp-admin/. Never add a name here.
BEFORE = """
add_section apply_approved_action audit_page_seo audit_site_seo check_launch_readiness check_page create_entry create_image_upload_link
create_redirect delete_image delete_redirect discard_drafts get_approval_request get_content get_content_history get_content_schemas get_image
get_internal_links get_page_sections get_page_seo get_page_seo_history get_section_types get_site_info get_site_settings get_sitemap_report
get_tracking_health get_tracking_plan list_approval_requests list_collections list_content list_drafts list_entries list_form_messages list_forms
list_images list_pages list_redirects mark_form_message publish_content publish_page_drafts read_page reorder_sections restore_content_revision
restore_page_seo save_chat_image set_entry_published set_section_image set_section_visibility update_business_details update_content_draft
update_image_details update_page_seo update_section_draft view_image view_page wait_for_words
""".split()


def keep_closed(apps, schema_editor):
    Control = apps.get_model('mcp_access', 'McpControl')
    before = [*BEFORE, *getattr(settings, 'MCP_TOOLS_BEFORE_THE_LIST', ())]
    for row in Control.objects.exclude(disabled_tools=[]):
        row.only_listed, row.known_tools = True, sorted(before)
        row.open_tools = [n for n in before if n not in row.disabled_tools]
        row.save(update_fields=['only_listed', 'known_tools', 'open_tools'])


class Migration(migrations.Migration):
    dependencies = [('mcp_access', '0003_long_jobs')]

    operations = [
        migrations.AddField('mcpcontrol', 'only_listed', models.BooleanField(default=False)),
        migrations.AddField('mcpcontrol', 'open_tools', models.JSONField(blank=True, default=list)),
        migrations.AddField('mcpcontrol', 'known_tools', models.JSONField(blank=True, default=list)),
        migrations.RunPython(keep_closed, migrations.RunPython.noop),
    ]
