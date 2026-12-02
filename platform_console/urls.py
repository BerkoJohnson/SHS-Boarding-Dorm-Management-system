from django.urls import path

from platform_console.views.auth import login_view, logout_view
from platform_console.views.dashboard import dashboard_view
from platform_console.views.tenants import (
    tenant_add_domain,
    tenant_detail_view,
    tenant_edit_features,
    tenant_list_view,
    tenant_set_primary,
    tenant_set_status,
)

app_name = "platform_console"

urlpatterns = [
    path("login/", login_view, name="login"),
    path("logout/", logout_view, name="logout"),
    path("", dashboard_view, name="dashboard"),
    path("schools/", tenant_list_view, name="tenant_list"),
    path("schools/<str:schema_name>/", tenant_detail_view, name="tenant_detail"),
    path(
        "schools/<str:schema_name>/domains/add/",
        tenant_add_domain,
        name="tenant_add_domain",
    ),
    path(
        "schools/<str:schema_name>/domains/primary/",
        tenant_set_primary,
        name="tenant_set_primary",
    ),
    path(
        "schools/<str:schema_name>/status/",
        tenant_set_status,
        name="tenant_set_status",
    ),
    path(
        "schools/<str:schema_name>/features/",
        tenant_edit_features,
        name="tenant_edit_features",
    ),
]
