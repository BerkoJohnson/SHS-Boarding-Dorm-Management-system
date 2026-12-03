from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from platform_console.decorators import platform_required
from platform_console.forms.billing import (
    InvoiceGenerateForm,
    InvoicePaymentForm,
    SubscriptionForm,
)
from tenancy.models import (
    InvoiceStatus,
    PlanTier,
    Tenant,
    TenantInvoice,
)
from tenancy.services.invoicing import (
    cancel_invoice,
    generate_invoice,
    issue_invoice,
    mark_invoice_paid,
)
from tenancy.services.subscriptions import (
    get_or_create_subscription,
    update_subscription,
)


@platform_required
def billing_invoices(request):
    status = request.GET.get("status", "all")
    invoices = TenantInvoice.objects.select_related("tenant").all()
    if status in {choice.value for choice in InvoiceStatus}:
        invoices = invoices.filter(status=status)
    context = {
        "invoices": invoices[:200],
        "tenants": Tenant.objects.all().order_by("name"),
        "selected_status": status,
        "status_choices": InvoiceStatus.choices,
        "generate_form": InvoiceGenerateForm(),
        "platform_page_heading": "Billing",
        "show_console_shell": True,
    }
    return render(
        request,
        "platform_console/billing/invoices.html",
        context,
    )


@platform_required
def billing_invoice_detail(request, invoice_number):
    invoice = get_object_or_404(
        TenantInvoice.objects.select_related("tenant").prefetch_related("line_items"),
        invoice_number=invoice_number,
    )
    context = {
        "invoice": invoice,
        "payment_form": InvoicePaymentForm(),
        "platform_page_heading": "Invoice",
        "show_console_shell": True,
    }
    return render(
        request,
        "platform_console/billing/invoice_detail.html",
        context,
    )


@require_POST
@platform_required
def billing_generate(request):
    form = InvoiceGenerateForm(request.POST)
    tenant_id = request.POST.get("tenant")
    tenant = get_object_or_404(Tenant, pk=tenant_id)
    if not form.is_valid():
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error)
        return redirect("platform_console:billing")
    try:
        invoice = generate_invoice(
            tenant,
            start_date=form.cleaned_data["billing_start"],
            end_date=form.cleaned_data["billing_end"],
            due_date=form.cleaned_data["due_date"],
            operator=request.user.get_username(),
        )
        messages.success(request, f"Generated {invoice.invoice_number}.")
        return redirect(
            "platform_console:billing_invoice_detail",
            invoice_number=invoice.invoice_number,
        )
    except ValueError as error:
        messages.error(request, str(error))
        return redirect("platform_console:billing")


@require_POST
@platform_required
def billing_issue(request, invoice_number):
    invoice = get_object_or_404(TenantInvoice, invoice_number=invoice_number)
    try:
        issue_invoice(invoice, operator=request.user.get_username())
        messages.success(request, f"Issued {invoice.invoice_number}.")
    except ValueError as error:
        messages.error(request, str(error))
    return redirect(
        "platform_console:billing_invoice_detail",
        invoice_number=invoice_number,
    )


@require_POST
@platform_required
def billing_mark_paid(request, invoice_number):
    invoice = get_object_or_404(TenantInvoice, invoice_number=invoice_number)
    form = InvoicePaymentForm(request.POST)
    if not form.is_valid():
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error)
        return redirect(
            "platform_console:billing_invoice_detail",
            invoice_number=invoice_number,
        )
    try:
        mark_invoice_paid(
            invoice,
            payment_ref=form.cleaned_data["payment_ref"],
            operator=request.user.get_username(),
        )
        messages.success(request, f"Marked {invoice.invoice_number} paid.")
    except ValueError as error:
        messages.error(request, str(error))
    return redirect(
        "platform_console:billing_invoice_detail",
        invoice_number=invoice_number,
    )


@require_POST
@platform_required
def billing_cancel(request, invoice_number):
    invoice = get_object_or_404(TenantInvoice, invoice_number=invoice_number)
    try:
        cancel_invoice(invoice, operator=request.user.get_username())
        messages.success(request, f"Cancelled {invoice.invoice_number}.")
    except ValueError as error:
        messages.error(request, str(error))
    return redirect(
        "platform_console:billing_invoice_detail",
        invoice_number=invoice_number,
    )


@platform_required
def billing_rate_cards(request):
    if request.method == "POST":
        tenant = get_object_or_404(Tenant, pk=request.POST.get("tenant"))
        plan_tier = request.POST.get("plan_tier")
        if plan_tier not in PlanTier.values:
            messages.error(request, "Select a valid subscription plan.")
            return redirect("platform_console:billing_rate_cards")
        try:
            update_subscription(
                tenant,
                operator=request.user.get_username(),
                plan_tier=plan_tier,
            )
            messages.success(request, f"Plan updated for {tenant.name}.")
        except ValueError as error:
            messages.error(request, str(error))
        return redirect("platform_console:billing_rate_cards")

    tenants = Tenant.objects.select_related("subscription").all()
    context = {
        "tenants": tenants,
        "plan_choices": PlanTier.choices,
        "subscription_form": SubscriptionForm(),
        "platform_page_heading": "Billing",
        "show_console_shell": True,
    }
    return render(
        request,
        "platform_console/billing/rate_cards.html",
        context,
    )
