from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction

from tenancy.feature_defaults import PLAN_DEFAULTS
from tenancy.models import PlanTier, Tenant, TenantSubscription
from tenancy.services.audit import record_platform_event

BOOLEAN_FEATURES = {
    "roll_call": "Roll call and attendance tracking",
    "exeat_gate": "Exeat requests, approvals, and gate movement records",
    "student_id_cards": "QR-coded student ID card generation and export",
    "sms_dispatch": "Parent/guardian SMS notifications and broadcast",
    "roster_import": "Bulk student roster import (CSV/Excel)",
    "advanced_reports": "Advanced operational reports and audit exports",
    "priority_support": "Priority business-hours SLA support",
    "academic_features": "Academic timetable, teaching workspace, and curriculum management",
}

LIMIT_FEATURES = {
    "max_students": "Maximum enrolled students",
    "max_staff": "Maximum staff accounts",
    "max_dormitories": "Maximum configured dormitories",
    "max_sms_monthly": "Monthly SMS segment limit (0=none; leave unset for unlimited)",
}


def get_tenant_subscription(
    tenant: Tenant, *, create_if_missing: bool = False
) -> TenantSubscription | None:
    subscription = getattr(tenant, "subscription", None)
    if subscription is not None or not create_if_missing:
        return subscription
    subscription, _ = TenantSubscription.objects.get_or_create(
        tenant=tenant,
        defaults={"plan_tier": PlanTier.FREE},
    )
    return subscription


def get_feature_entitlements(
    tenant: Tenant, *, create_if_missing: bool = False
) -> dict[str, Any]:
    subscription = get_tenant_subscription(
        tenant, create_if_missing=create_if_missing
    )
    plan_tier = subscription.plan_tier if subscription else PlanTier.FREE
    features = dict(subscription.features or {}) if subscription else {}
    plan_defaults = PLAN_DEFAULTS.get(plan_tier, PLAN_DEFAULTS["free"])
    return {
        "subscription": subscription,
        "plan_tier": plan_tier,
        "features": features,
        "boolean_features": {
            key: features.get(key, plan_defaults.get(key, False))
            for key in BOOLEAN_FEATURES
        },
        "limit_features": {
            key: features.get(key, plan_defaults.get(key)) for key in LIMIT_FEATURES
        },
    }


def update_feature_entitlements(
    tenant: Tenant,
    *,
    operator: str,
    boolean_values: dict[str, bool] | None = None,
    limit_values: dict[str, int | None] | None = None,
    reset_to_plan: bool = False,
) -> TenantSubscription:
    invalid_boolean = set(boolean_values or {}) - set(BOOLEAN_FEATURES)
    invalid_limits = set(limit_values or {}) - set(LIMIT_FEATURES)
    if invalid_boolean:
        raise ValidationError(f"Unknown boolean features: {', '.join(sorted(invalid_boolean))}.")
    if invalid_limits:
        raise ValidationError(f"Unknown limit keys: {', '.join(sorted(invalid_limits))}.")

    with transaction.atomic():
        subscription = get_tenant_subscription(tenant, create_if_missing=True)
        original_features = dict(subscription.features or {})
        if reset_to_plan:
            plan_key = (
                subscription.plan_tier
                if subscription.plan_tier in PLAN_DEFAULTS
                else "free"
            )
            updated_features = dict(PLAN_DEFAULTS[plan_key])
            subscription.features = updated_features
            subscription.save(update_fields=["features", "updated_at"])
            record_platform_event(
                action="feature_reset",
                tenant_schema=tenant.schema_name,
                detail=f"All features reset to '{plan_key}' plan defaults.",
                operator=operator,
                metadata={"plan_tier": plan_key, "defaults": updated_features},
            )
            return subscription

        updated_features = dict(original_features)
        for key, enabled in (boolean_values or {}).items():
            if not isinstance(enabled, bool):
                raise ValidationError(f"Feature '{key}' must be enabled or disabled.")
            old_value = updated_features.get(key, False)
            updated_features[key] = enabled
            if old_value != enabled:
                record_platform_event(
                    action="feature_toggle",
                    tenant_schema=tenant.schema_name,
                    detail=f"Feature '{key}' changed from {old_value} to {enabled}.",
                    operator=operator,
                    metadata={"feature": key, "old": old_value, "new": enabled},
                )

        for key, value in (limit_values or {}).items():
            if value is not None and (not isinstance(value, int) or value < 0):
                raise ValidationError(
                    f"Limit '{key}' must be a non-negative integer or unlimited."
                )
            old_value = updated_features.get(key)
            updated_features[key] = value
            if old_value != value:
                record_platform_event(
                    action="feature_set_limit",
                    tenant_schema=tenant.schema_name,
                    detail=f"Limit '{key}' changed from {old_value} to {value}.",
                    operator=operator,
                    metadata={"limit": key, "old": old_value, "new": value},
                )

        subscription.features = updated_features
        subscription.save(update_fields=["features", "updated_at"])
    return subscription
