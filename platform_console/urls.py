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
from platform_console.views.onboarding import (
    onboarding_job_progress,
    onboarding_pipeline,
    onboarding_start_provision,
    onboarding_wizard,
)
from platform_console.views.billing import (
    billing_cancel,
    billing_generate,
    billing_invoice_detail,
    billing_invoices,
    billing_issue,
    billing_mark_paid,
    billing_rate_cards,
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
    path("onboarding/", onboarding_pipeline, name="onboarding_pipeline"),
    path("onboarding/new/", onboarding_wizard, name="onboarding_new"),
    path(
        "onboarding/<int:session_id>/",
        onboarding_wizard,
        name="onboarding_wizard",
    ),
    path(
        "onboarding/<int:session_id>/provision/",
        onboarding_start_provision,
        name="onboarding_start_provision",
    ),
    path(
        "onboarding/<int:session_id>/progress/",
        onboarding_job_progress,
        name="onboarding_job_progress",
    ),
    path("billing/", billing_invoices, name="billing"),
    path("billing/rates/", billing_rate_cards, name="billing_rate_cards"),
    path("billing/generate/", billing_generate, name="billing_generate"),
    path(
        "billing/invoices/<str:invoice_number>/",
        billing_invoice_detail,
        name="billing_invoice_detail",
    ),
    path(
        "billing/invoices/<str:invoice_number>/issue/",
        billing_issue,
        name="billing_issue",
    ),
    path(
        "billing/invoices/<str:invoice_number>/paid/",
        billing_mark_paid,
        name="billing_mark_paid",
    ),
    path(
        "billing/invoices/<str:invoice_number>/cancel/",
        billing_cancel,
        name="billing_cancel",
    ),
]
