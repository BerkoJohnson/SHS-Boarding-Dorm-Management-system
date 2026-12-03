import calendar
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone

from tenancy.models import (
    InvoiceStatus,
    Tenant,
    TenantInvoice,
    TenantInvoiceLineItem,
    TenantSubscription,
)
from tenancy.services.audit import record_platform_event
from tenancy.services.subscriptions import get_or_create_subscription


def generate_invoice_number(schema_name: str, start_date: date) -> str:
    prefix = f"INV-{schema_name.upper()}-{start_date:%Y%m}"
    last = (
        TenantInvoice.objects.filter(invoice_number__startswith=prefix)
        .order_by("-invoice_number")
        .first()
    )
    if last:
        try:
            sequence = int(last.invoice_number.rsplit("-", 1)[1]) + 1
        except (IndexError, ValueError):
            sequence = 1
    else:
        sequence = 1
    return f"{prefix}-{sequence:03d}"


def calculate_three_pillar_charges(
    tenant: Tenant,
    subscription: TenantSubscription,
    start_date: date,
    end_date: date,
) -> dict[str, Any]:
    enrolled_count = 0
    sms_sent_count = 0
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT 1 FROM information_schema.schemata WHERE schema_name = %s",
            [tenant.schema_name],
        )
        if not cursor.fetchone():
            raise ValueError(
                f"Tenant schema '{tenant.schema_name}' does not exist; "
                "invoice metrics cannot be calculated."
            )

    with tenant:
        from core.models import SMSDelivery, Student

        enrolled_status = getattr(
            getattr(Student, "EnrollmentStatus", None),
            "ENROLLED",
            "Enrolled",
        )
        enrolled_count = Student.objects.filter(status=enrolled_status).count()
        sms_sent_count = SMSDelivery.objects.filter(
            status=SMSDelivery.Status.SENT,
            sent_at__date__range=(start_date, end_date),
        ).count()

    line_items = []
    if subscription.is_pilot_flat_fee:
        line_items.append({
            "description": f"Pilot Agreement Flat Subscription ({tenant.name})",
            "quantity": Decimal("1.00"),
            "unit_price": subscription.pilot_flat_amount,
            "line_total": subscription.pilot_flat_amount,
            "category": "base",
        })
    else:
        line_items.append({
            "description": (
                f"Base platform fee ({subscription.plan_tier.capitalize()} tier / term)"
            ),
            "quantity": Decimal("1.00"),
            "unit_price": subscription.base_fee,
            "line_total": subscription.base_fee,
            "category": "base",
        })
        months = Decimal(subscription.months_per_term or 3)
        term_student_rate = round(
            subscription.rate_per_student_month * months,
            2,
        )
        student_total = round(Decimal(enrolled_count) * term_student_rate, 2)
        line_items.append({
            "description": (
                f"Student enrollment ({enrolled_count} students @ "
                f"{subscription.currency} {subscription.rate_per_student_month:.2f}/mo "
                f"x {months} months)"
            ),
            "quantity": Decimal(enrolled_count),
            "unit_price": term_student_rate,
            "line_total": student_total,
            "category": "students",
        })

    if subscription.include_hosting_fee and subscription.infra_cost_basis_monthly > 0:
        months = Decimal(subscription.months_per_term or 3)
        infra_unit_rate = round(
            subscription.infra_cost_basis_monthly
            * (
                Decimal("1.0")
                + subscription.infra_margin_percent / Decimal("100.0")
            ),
            2,
        )
        line_items.append({
            "description": (
                "Cloud Hosting & Database "
                f"(Render compute/worker/Redis + Neon DB @ "
                f"{subscription.currency} {infra_unit_rate:.2f}/mo "
                f"x {months} months)"
            ),
            "quantity": months,
            "unit_price": infra_unit_rate,
            "line_total": round(infra_unit_rate * months, 2),
            "category": "infrastructure",
        })

    sms_unit_rate = subscription.rate_per_sms or round(
        subscription.sms_cost_basis
        * (
            Decimal("1.0")
            + subscription.sms_margin_percent / Decimal("100.0")
        ),
        4,
    )
    line_items.append({
        "description": (
            f"SMS notifications ({sms_sent_count} messages @ "
            f"{subscription.currency} {sms_unit_rate:.4f})"
        ),
        "quantity": Decimal(sms_sent_count),
        "unit_price": sms_unit_rate,
        "line_total": round(Decimal(sms_sent_count) * sms_unit_rate, 2),
        "category": "sms",
    })

    subtotal = sum(
        (item["line_total"] for item in line_items),
        Decimal("0.00"),
    )
    return {
        "line_items": line_items,
        "subtotal": subtotal,
        "tax": Decimal("0.00"),
        "total": subtotal,
    }


def generate_invoice(
    tenant: Tenant,
    *,
    start_date: date,
    end_date: date,
    due_date: date | None = None,
    operator: str = "cli",
) -> TenantInvoice:
    existing = TenantInvoice.objects.filter(
        tenant=tenant,
        billing_period_start=start_date,
        billing_period_end=end_date,
    ).exclude(status=InvoiceStatus.CANCELLED).first()
    if existing:
        raise ValueError(
            f"Active invoice already exists for period "
            f"{start_date} to {end_date}: '{existing.invoice_number}'."
        )

    subscription = get_or_create_subscription(tenant)
    calculation = calculate_three_pillar_charges(
        tenant,
        subscription,
        start_date,
        end_date,
    )
    invoice_number = generate_invoice_number(
        tenant.schema_name,
        start_date,
    )
    with transaction.atomic():
        invoice = TenantInvoice.objects.create(
            tenant=tenant,
            invoice_number=invoice_number,
            status=InvoiceStatus.DRAFT,
            billing_period_start=start_date,
            billing_period_end=end_date,
            due_date=due_date or end_date,
            subtotal=calculation["subtotal"],
            tax_amount=calculation["tax"],
            total_amount=calculation["total"],
            currency=subscription.currency or "GHS",
            plan_tier_snapshot=subscription.plan_tier,
        )
        for item in calculation["line_items"]:
            TenantInvoiceLineItem.objects.create(
                invoice=invoice,
                description=item["description"],
                quantity=item["quantity"],
                unit_price=item["unit_price"],
                line_total=item["line_total"],
                category=item["category"],
            )
    record_platform_event(
        action="invoice_generate",
        tenant_schema=tenant.schema_name,
        detail=(
            f"Generated invoice {invoice_number} for period "
            f"{start_date} to {end_date}. Total: "
            f"{invoice.currency} {invoice.total_amount:,.2f}."
        ),
        operator=operator,
        metadata={
            "invoice_number": invoice_number,
            "subtotal": str(invoice.subtotal),
            "total": str(invoice.total_amount),
            "plan_tier": subscription.plan_tier,
        },
    )
    return invoice


def mark_invoice_paid(
    invoice: TenantInvoice,
    *,
    payment_ref: str,
    operator: str,
) -> TenantInvoice:
    if invoice.status == InvoiceStatus.PAID:
        raise ValueError(f"Invoice '{invoice.invoice_number}' is already paid.")
    invoice.status = InvoiceStatus.PAID
    invoice.paid_at = timezone.now()
    invoice.payment_reference = payment_ref
    invoice.save(update_fields=[
        "status",
        "paid_at",
        "payment_reference",
        "updated_at",
    ])
    record_platform_event(
        action="invoice_mark_paid",
        tenant_schema=invoice.tenant.schema_name,
        detail=(
            f"Invoice {invoice.invoice_number} marked as PAID. "
            f"Reference: '{payment_ref}'."
        ),
        operator=operator,
        metadata={
            "invoice_number": invoice.invoice_number,
            "total_amount": str(invoice.total_amount),
            "payment_ref": payment_ref,
        },
    )
    return invoice


def issue_invoice(
    invoice: TenantInvoice,
    *,
    operator: str,
) -> TenantInvoice:
    if invoice.status == InvoiceStatus.PAID:
        raise ValueError("A paid invoice cannot be issued again.")
    if invoice.status == InvoiceStatus.CANCELLED:
        raise ValueError("A cancelled invoice cannot be issued.")
    invoice.status = InvoiceStatus.ISSUED
    invoice.save(update_fields=["status", "updated_at"])
    record_platform_event(
        action="invoice_issue",
        tenant_schema=invoice.tenant.schema_name,
        detail=f"Invoice {invoice.invoice_number} issued.",
        operator=operator,
        metadata={"invoice_number": invoice.invoice_number},
    )
    return invoice


def cancel_invoice(
    invoice: TenantInvoice,
    *,
    operator: str,
) -> TenantInvoice:
    if invoice.status == InvoiceStatus.PAID:
        raise ValueError("Cannot cancel an invoice that has already been paid.")
    invoice.status = InvoiceStatus.CANCELLED
    invoice.save(update_fields=["status", "updated_at"])
    record_platform_event(
        action="invoice_cancel",
        tenant_schema=invoice.tenant.schema_name,
        detail=f"Invoice {invoice.invoice_number} cancelled.",
        operator=operator,
        metadata={"invoice_number": invoice.invoice_number},
    )
    return invoice


def mark_overdue_invoices(as_of: date | None = None) -> int:
    as_of = as_of or timezone.now().date()
    return TenantInvoice.objects.filter(
        status=InvoiceStatus.ISSUED,
        due_date__lt=as_of,
    ).update(status=InvoiceStatus.OVERDUE)
