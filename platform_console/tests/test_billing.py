from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase, override_settings
from django_pgschemas.schema import activate_public

from tenancy.models import (
    InvoiceStatus,
    PlanTier,
    Tenant,
    TenantInvoice,
    TenantSubscription,
)


class PlatformRequestMarkerMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.is_platform_console = True
        return self.get_response(request)


@override_settings(
    ALLOWED_HOSTS=["platform.example.test"],
    PLATFORM_ADMIN_DOMAIN="platform.example.test",
    ROOT_URLCONF="schoolsystem.urls_platform",
    TENANCY_ENABLED=True,
    AUTHENTICATION_BACKENDS=["django.contrib.auth.backends.ModelBackend"],
    MIDDLEWARE=[
        "django.middleware.security.SecurityMiddleware",
        "django.contrib.sessions.middleware.SessionMiddleware",
        "django.middleware.common.CommonMiddleware",
        "django.middleware.csrf.CsrfViewMiddleware",
        "django.contrib.auth.middleware.AuthenticationMiddleware",
        "django.contrib.messages.middleware.MessageMiddleware",
        "platform_console.tests.test_billing.PlatformRequestMarkerMiddleware",
    ],
)
class PlatformBillingTests(TestCase):
    def setUp(self):
        activate_public()
        operator = get_user_model().objects.create_user(
            username="billing-owner",
            password="a-strong-test-password",
        )
        operator.groups.add(Group.objects.create(name="platform_billing"))
        self.client.force_login(operator)
        self.tenant = Tenant.objects.create(
            name="North Senior High",
            schema_name="north_senior_high",
            is_active=True,
        )
        activate_public()

    def test_billing_register_and_invoice_detail_render(self):
        invoice = TenantInvoice.objects.create(
            tenant=self.tenant,
            invoice_number="INV-NORTH-202612-001",
            status=InvoiceStatus.ISSUED,
            billing_period_start=date(2026, 12, 1),
            billing_period_end=date(2026, 12, 31),
            due_date=date(2026, 12, 31),
            subtotal=Decimal("100.00"),
            tax_amount=Decimal("0.00"),
            total_amount=Decimal("100.00"),
            currency="GHS",
        )

        response = self.client.get(
            "/billing/",
            HTTP_HOST="platform.example.test",
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "INV-NORTH-202612-001")

        response = self.client.get(
            f"/billing/invoices/{invoice.invoice_number}/",
            HTTP_HOST="platform.example.test",
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Mark paid")

    def test_rate_cards_page_render(self):
        response = self.client.get(
            "/billing/rates/",
            HTTP_HOST="platform.example.test",
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Subscription rate cards")
        self.assertContains(response, "Plan for North Senior High")

    def test_rate_cards_plan_select_updates_subscription(self):
        response = self.client.post(
            "/billing/rates/",
            {"tenant": self.tenant.pk, "plan_tier": PlanTier.STARTER},
            HTTP_HOST="platform.example.test",
        )

        self.assertRedirects(
            response,
            "/billing/rates/",
            fetch_redirect_response=False,
        )
        subscription = TenantSubscription.objects.get(tenant=self.tenant)
        self.assertEqual(subscription.plan_tier, PlanTier.STARTER)
        self.assertEqual(subscription.base_fee, Decimal("500.00"))

    def test_rate_cards_rejects_invalid_plan(self):
        response = self.client.post(
            "/billing/rates/",
            {"tenant": self.tenant.pk, "plan_tier": "unknown"},
            HTTP_HOST="platform.example.test",
        )

        self.assertRedirects(
            response,
            "/billing/rates/",
            fetch_redirect_response=False,
        )
        self.assertFalse(TenantSubscription.objects.filter(tenant=self.tenant).exists())
        messages = list(response.wsgi_request._messages)
        self.assertTrue(
            any(
                "Select a valid subscription plan." in message.message
                for message in messages
            )
        )
