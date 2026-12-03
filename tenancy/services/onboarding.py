from django.core.exceptions import ValidationError
from django.utils.dateparse import parse_date

from tenancy.models import (
    OnboardingSession,
    OnboardingStatus,
)
from tenancy.services.provisioning import (
    create_tenant_administrator,
    provision_tenant,
)
from tenancy.services.school_setup import (
    commit_tenant_roster,
    create_onboarding_structure,
    preview_tenant_roster,
    save_onboarding_calendar,
)
from tenancy.services.status import set_tenant_status, validate_tenant_activation
from tenancy.services.subscriptions import update_subscription


def save_onboarding_step(
    session: OnboardingSession,
    *,
    step: int,
    values: dict,
    complete_step: bool = True,
) -> OnboardingSession:
    if step < 1 or step > 10:
        raise ValidationError("Invalid onboarding step.")
    if session.status == OnboardingStatus.COMPLETED:
        raise ValidationError("A completed onboarding session cannot be changed.")
    if step > session.completed_step + 1:
        raise ValidationError(
            "Complete each onboarding step in order before moving ahead."
        )
    data = dict(session.step_data or {})
    data.update(values)
    session.step_data = data
    if complete_step:
        session.completed_step = max(session.completed_step, step)
        session.current_step = max(
            session.current_step,
            min(10, step + 1),
        )
    session.save(
        update_fields=[
            "step_data",
            "current_step",
            "completed_step",
            "status",
            "updated_at",
        ]
    )
    return session


def provision_onboarding_session(
    session: OnboardingSession,
    *,
    operator: str,
):
    data = session.step_data or {}
    required = ("school_name", "schema_name", "domain")
    missing = [key for key in required if not str(data.get(key, "")).strip()]
    if missing:
        raise ValidationError(
            "Missing onboarding fields: " + ", ".join(missing)
        )
    tenant = provision_tenant(
        name=data["school_name"],
        schema_name=data["schema_name"],
        domain_name=data["domain"],
        operator=operator,
    )
    update_subscription(
        tenant,
        operator=operator,
        plan_tier=data.get("plan_tier", "free"),
        apply_plan_defaults=True,
        billing_cycle=data.get("billing_cycle", "termly"),
        currency=data.get("currency", "GHS"),
        feature_overrides={
            key: data.get(key)
            for key in (
                "max_students",
                "max_staff",
                "max_dormitories",
                "max_sms_monthly",
            )
        },
    )
    session.tenant = tenant
    session.status = OnboardingStatus.PROVISIONING
    session.current_step = 6
    session.save(
        update_fields=["tenant", "status", "current_step", "updated_at"]
    )
    if session.job_id:
        session.job.progress = 80
        session.job.log = "Tenant schema and subscription are ready."
        session.job.save(
            update_fields=["progress", "log", "updated_at"]
        )
    return tenant


def apply_onboarding_step(
    session: OnboardingSession,
    *,
    step: int,
    values: dict,
    operator: str,
) -> None:
    tenant = session.tenant
    if tenant is None:
        raise ValidationError("Provision the tenant before continuing onboarding.")

    if step == 6:
        if values.get("create_admin"):
            username = str(values.get("username") or "").strip()
            if not username:
                raise ValidationError(
                    "Enter a username or choose not to create an administrator."
                )
            create_tenant_administrator(
                schema_name=tenant.schema_name,
                username=username,
                email=values.get("email", ""),
                first_name=values.get("first_name", ""),
                last_name=values.get("last_name", ""),
            )
    elif step == 7:
        with tenant:
            save_onboarding_calendar(
                start_date=_date_value(values.get("academic_year_start")),
                end_date=_date_value(values.get("academic_year_end")),
                term=str(values.get("term", "")),
                term_start=_date_value(values.get("term_start")),
                term_end=_date_value(values.get("term_end")),
            )
    elif step == 8:
        if not values.get("skip_structure"):
            with tenant:
                create_onboarding_structure(**values.get("structure", {}))
    elif step == 10 and values.get("activate_after_ready"):
        set_tenant_status(
            tenant,
            is_active=True,
            operator=operator,
        )
    elif step == 10:
        validate_tenant_activation(tenant)


def process_onboarding_roster(
    session: OnboardingSession,
    uploaded_file,
    *,
    commit: bool = False,
):
    if session.tenant is None:
        raise ValidationError("Provision the tenant before importing its roster.")
    with session.tenant:
        validation = preview_tenant_roster(uploaded_file)
        imported_count = 0
        errors = list(validation.errors)
        if commit and validation.is_valid:
            imported_count, errors = commit_tenant_roster(validation)
    return validation, imported_count, errors


def _date_value(value):
    if hasattr(value, "year"):
        return value
    parsed = parse_date(str(value or ""))
    if parsed is None:
        raise ValidationError("Enter a valid calendar date.")
    return parsed
