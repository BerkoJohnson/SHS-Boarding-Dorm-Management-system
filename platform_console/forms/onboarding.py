from django import forms

from tenancy.feature_defaults import PLAN_DEFAULTS
from tenancy.models import BillingCycle, PlanTier, normalize_domain


TEXT_CONTROL_CLASS = (
    "mt-2 min-h-11 w-full rounded-lg border border-slate-300 bg-white px-3 "
    "text-sm text-slate-900 shadow-sm outline-none transition "
    "placeholder:text-slate-400 focus:border-violet-500 focus:ring-2 "
    "focus:ring-violet-500/20 disabled:cursor-not-allowed disabled:bg-slate-100 "
    "disabled:text-slate-400 dark:border-slate-600 dark:bg-slate-900 "
    "dark:text-slate-100 dark:placeholder:text-slate-500"
)
CHECKBOX_CLASS = (
    "h-4 w-4 rounded border-slate-300 text-violet-600 "
    "focus:ring-2 focus:ring-violet-500/30 dark:border-slate-600"
)
FILE_CONTROL_CLASS = (
    "mt-2 block w-full rounded-lg border border-slate-300 bg-white text-sm "
    "text-slate-700 file:mr-3 file:min-h-11 file:border-0 file:bg-violet-50 "
    "file:px-4 file:text-sm file:font-semibold file:text-violet-700 "
    "dark:border-slate-600 dark:bg-slate-900 dark:text-slate-200 "
    "dark:file:bg-violet-500/10 dark:file:text-violet-300"
)


class StyledOnboardingForm(forms.Form):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field_name, field in self.fields.items():
            widget = field.widget
            widget_type = getattr(widget, "input_type", None)
            if isinstance(widget, forms.CheckboxInput):
                widget.attrs.update({
                    "class": CHECKBOX_CLASS,
                    "style": "accent-color: #7c3aed",
                })
            elif isinstance(widget, forms.FileInput):
                widget.attrs.update({"class": FILE_CONTROL_CLASS})
            else:
                widget.attrs.update({"class": TEXT_CONTROL_CLASS})
            if field_name in {"school_name", "username", "first_name", "last_name"}:
                widget.attrs.setdefault("autocomplete", "name")
            if field_name == "email":
                widget.attrs.setdefault("autocomplete", "email")
            if field_name in {"schema_name", "domain"}:
                widget.attrs.setdefault("autocapitalize", "none")
                widget.attrs.setdefault("autocorrect", "off")
                widget.attrs.setdefault("spellcheck", "false")
            if widget_type in {"date", "text", "number", "select"}:
                widget.attrs.setdefault("enterkeyhint", "next")


class OnboardingIdentityForm(StyledOnboardingForm):
    school_name = forms.CharField(max_length=150)
    schema_name = forms.SlugField(max_length=63)
    domain = forms.CharField(max_length=253)
    confirmed = forms.BooleanField(required=True)

    def clean_domain(self):
        return normalize_domain(self.cleaned_data["domain"])


class OnboardingDomainForm(StyledOnboardingForm):
    domain = forms.CharField(max_length=253)
    confirmed = forms.BooleanField(required=True)

    def clean_domain(self):
        return normalize_domain(self.cleaned_data["domain"])


class OnboardingPlanForm(StyledOnboardingForm):
    plan_tier = forms.ChoiceField(choices=PlanTier.choices)
    billing_cycle = forms.ChoiceField(choices=BillingCycle.choices)
    currency = forms.CharField(max_length=3, initial="GHS")


class OnboardingFeaturesForm(StyledOnboardingForm):
    max_students = forms.IntegerField(min_value=0, required=False)
    max_staff = forms.IntegerField(min_value=0, required=False)
    max_dormitories = forms.IntegerField(min_value=0, required=False)
    max_sms_monthly = forms.IntegerField(min_value=0, required=False)

    def __init__(self, *args, plan_tier="free", **kwargs):
        super().__init__(*args, **kwargs)
        defaults = PLAN_DEFAULTS.get(plan_tier, PLAN_DEFAULTS["free"])
        for key in (
            "max_students",
            "max_staff",
            "max_dormitories",
            "max_sms_monthly",
        ):
            self.fields[key].initial = defaults.get(key)


class OnboardingAdminForm(StyledOnboardingForm):
    username = forms.CharField(max_length=150)
    email = forms.EmailField(required=False)
    first_name = forms.CharField(max_length=150, required=False)
    last_name = forms.CharField(max_length=150, required=False)
    create_admin = forms.BooleanField(required=False, initial=True)


class OnboardingCalendarForm(StyledOnboardingForm):
    academic_year_start = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    academic_year_end = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    term = forms.ChoiceField(choices=(("1", "Term 1"), ("2", "Term 2"), ("3", "Term 3")))
    term_start = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    term_end = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))


class OnboardingStructureForm(StyledOnboardingForm):
    create_houses = forms.BooleanField(required=False)
    create_dormitories = forms.BooleanField(required=False)
    create_rooms = forms.BooleanField(required=False)
    create_programmes = forms.BooleanField(required=False)
    create_class_groups = forms.BooleanField(required=False)
    skip_structure = forms.BooleanField(required=False)


class OnboardingRosterForm(StyledOnboardingForm):
    roster_file = forms.FileField(required=False)
    skip_roster = forms.BooleanField(required=False)


class OnboardingReadinessForm(StyledOnboardingForm):
    activate_after_ready = forms.BooleanField(required=False)
