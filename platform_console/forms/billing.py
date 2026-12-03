from django import forms

from tenancy.models import PlanTier


TEXT_CONTROL_CLASS = (
    "mt-2 min-h-11 w-full rounded-lg border border-slate-300 bg-white px-3 "
    "text-sm text-slate-900 shadow-sm outline-none transition "
    "focus:border-violet-500 focus:ring-2 focus:ring-violet-500/20 "
    "dark:border-slate-600 dark:bg-slate-900 dark:text-slate-100"
)


class StyledBillingForm(forms.Form):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = TEXT_CONTROL_CLASS


class SubscriptionForm(StyledBillingForm):
    plan_tier = forms.ChoiceField(choices=PlanTier.choices)
    apply_plan_defaults = forms.BooleanField(required=False)
    base_fee = forms.DecimalField(min_value=0, required=False)
    rate_per_student_month = forms.DecimalField(min_value=0, required=False)
    infra_cost_basis_monthly = forms.DecimalField(min_value=0, required=False)
    infra_margin_percent = forms.DecimalField(min_value=0, required=False)
    sms_package = forms.ChoiceField(
        choices=[(key, f"{key} GHS package") for key in (10, 20, 50, 100, 200, 500, 1000, 2000, 3000, 5000)],
        required=False,
    )
    sms_margin_percent = forms.DecimalField(min_value=0, required=False)
    currency = forms.CharField(max_length=3, required=False)
    include_hosting_fee = forms.BooleanField(required=False)


class InvoiceGenerateForm(StyledBillingForm):
    billing_start = forms.DateField(
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    billing_end = forms.DateField(
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    due_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}),
    )


class InvoicePaymentForm(StyledBillingForm):
    payment_ref = forms.CharField(max_length=200)
