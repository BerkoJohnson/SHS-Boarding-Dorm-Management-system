from datetime import date
from decimal import Decimal

from django.test import TestCase

from tenancy.models import (
    InvoiceStatus,
    PlanTier,
    Tenant,
    TenantInvoice,
    TenantSubscription,
)
from tenancy.services.invoicing import (
    generate_invoice_number,
    mark_overdue_invoices,
)


class InvoiceServiceTests(TestCase):
    def setUp(self):
        self.tenant = Tenant.objects.create(
            name="Billing Test School",
            schema_name="billing_test_school",
            is_active=True,
        )
        TenantSubscription.objects.create(
            tenant=self.tenant,
            plan_tier=PlanTier.PILOT,
        )

    def test_invoice_number_is_sequence_based(self):
        TenantInvoice.objects.create(
            tenant=self.tenant,
            invoice_number="INV-BILLING_TEST_SCHOOL-202612-001",
            status=InvoiceStatus.DRAFT,
            billing_period_start=date(2026, 12, 1),
            billing_period_end=date(2026, 12, 31),
            due_date=date(2026, 12, 31),
            total_amount=Decimal("1.00"),
        )
        number = generate_invoice_number(
            "billing_test_school",
            date(2026, 12, 1),
        )
        self.assertEqual(number, "INV-BILLING_TEST_SCHOOL-202612-002")

    def test_issued_invoice_past_due_date_is_marked_overdue(self):
        invoice = TenantInvoice.objects.create(
            tenant=self.tenant,
            invoice_number="INV-BILLING_TEST_SCHOOL-202611-001",
            status=InvoiceStatus.ISSUED,
            billing_period_start=date(2026, 11, 1),
            billing_period_end=date(2026, 11, 30),
            due_date=date(2026, 11, 30),
            total_amount=Decimal("100.00"),
        )
        marked = mark_overdue_invoices(as_of=date(2026, 12, 1))
        invoice.refresh_from_db()
        self.assertEqual(marked, 1)
        self.assertEqual(invoice.status, InvoiceStatus.OVERDUE)
