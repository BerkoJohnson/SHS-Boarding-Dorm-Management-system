from django import forms

from tenancy.feature_defaults import PLAN_DEFAULTS
from tenancy.models import normalize_domain
from tenancy.services.features import BOOLEAN_FEATURES, LIMIT_FEATURES


class TenantDomainForm(forms.Form):
    domain = forms.CharField(max_length=253)
    primary = forms.BooleanField(required=False)
    confirmed = forms.BooleanField(
        required=True,
        label="I have verified control of this hostname",
    )

    def clean_domain(self):
        return normalize_domain(self.cleaned_data["domain"])


class TenantStatusForm(forms.Form):
    is_active = forms.BooleanField(required=False)
    schema_confirmation = forms.CharField(required=False)


class TenantFeatureForm(forms.Form):
    boolean_features = forms.MultipleChoiceField(
        choices=[(key, label) for key, label in BOOLEAN_FEATURES.items()],
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )

    def __init__(self, *args, plan_tier="free", entitlements=None, **kwargs):
        super().__init__(*args, **kwargs)
        entitlements = entitlements or {}
        boolean_values = entitlements.get("boolean_features", {})
        limit_values = entitlements.get("limit_features", {})
        plan_defaults = PLAN_DEFAULTS.get(plan_tier, PLAN_DEFAULTS["free"])
        for key, label in LIMIT_FEATURES.items():
            initial = limit_values.get(key, plan_defaults.get(key))
            self.fields[key] = forms.IntegerField(
                label=label,
                required=False,
                min_value=0,
                initial=initial,
                help_text="Leave blank for unlimited.",
                widget=forms.NumberInput(
                    attrs={
                        "class": "mt-2 min-h-11 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 dark:border-slate-600 dark:bg-slate-900 dark:text-white"
                    }
                ),
            )
        self.initial["boolean_features"] = [
            key for key, enabled in boolean_values.items() if enabled
        ]
