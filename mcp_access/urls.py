"""Mount at the site root: path('', include('mcp_access.urls')). Browser pages need the staff session cookie."""
from django.urls import include, path
from oauth2_provider import views as oauth

from . import views

# Chosen one by one. The library's own URL set also has pages where ANY signed-in customer could register a client.
oauth_patterns = [
    path('.well-known/oauth-authorization-server', oauth.OAuthServerMetadataView.as_view(), name='oauth-server-metadata'),
    path('oauth/authorize/', views.Consent.as_view(), name='authorize'),
    path('oauth/token/', oauth.TokenView.as_view(), name='token'),
    path('oauth/revoke/', oauth.RevokeTokenView.as_view(), name='revoke-token'),
    path('oauth/register/', oauth.DynamicClientRegistrationView.as_view(), name='dcr-register'),  # 404 unless MCP_OPEN_REGISTRATION=1
    path('oauth/register/<str:client_id>/', oauth.DynamicClientRegistrationManagementView.as_view(), name='dcr-register-management'),
]

urlpatterns = [
    path('', include((oauth_patterns, 'oauth2_provider'))),
    path('mcp-admin/login/', views.StaffLogin.as_view(), name='mcp-login'),
    path('mcp-admin/', views.connections, name='mcp-connections'),
    path('mcp-admin/tools/', views.tools, name='mcp-tools'),
    path('mcp-admin/brand/', views.brand_facts, name='mcp-brand'),
    path('mcp-admin/approvals/', views.approvals, name='mcp-approvals'),
    path('mcp-admin/approvals/<uuid:pk>/', views.approval, name='mcp-approval'),
    path('mcp-admin/upload/<str:token>/', views.upload, name='mcp-upload'),
    path('api/mcp/v1/introspect/', views.introspect),
    path('api/mcp/v1/catalogue/', views.catalogue),
    path('api/mcp/v1/delegate/', views.delegate),
    path('api/mcp/v1/tools/<str:name>/', views.run_tool),
]
