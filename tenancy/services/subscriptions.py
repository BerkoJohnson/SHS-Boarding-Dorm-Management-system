from decimal import Decimal

from tenancy.feature_defaults import PLAN_DEFAULTS
from tenancy.models import BillingCycle, PlanTier, Tenant, TenantSubscription
from tenancy.services.audit import record_platform_event


SMS_PACKAGES = {
    10: (307, Decimal("0.03257")),
    20: (649, Decimal("0.03082")),
    50: (1694, Decimal("0.02952")),
    100: (3508, Decimal("0.02851")),
    200: (7246, Decimal("0.02760")),
    500: (19083, Decimal("0.02620")),
    1000: (39062, Decimal("0.02560")),
    2000: (81300, Decimal("0.02460")),
    3000: (125000, Decimal("0.02400")),
    5000: (208333, Decimal("0.02400")),
}


TIER_RATE_DEFAULTS = {
    PlanTier.FREE: {
        "base_fee": Decimal("0.00"),
        "rate_per_student_month": Decimal("0.00"),
        "is_pilot_flat_fee": False,
        "pilot_flat_amount": Decimal("0.00"),
        "sms_cost_basis": Decimal("0.00000"),
        "rate_per_sms": Decimal("0.0000"),
    },
    PlanTier.STARTER: {
        "base_fee": Decimal("500.00"),
        "rate_per_student_month": Decimal("0.50"),
        "is_pilot_flat_fee": False,
        "pilot_flat_amount": Decimal("0.00"),
        "sms_cost_basis": Decimal("0.02760"),
        "rate_per_sms": Decimal("0.0317"),
    },
    PlanTier.STANDARD: {
        "base_fee": Decimal("1000.00"),
        "rate_per_student_month": Decimal("0.65"),
        "is_pilot_flat_fee": False,
        "pilot_flat_amount": Decimal("0.00"),
        "sms_cost_basis": Decimal("0.02620"),
        "rate_per_sms": Decimal("0.0301"),
    },
    PlanTier.PREMIUM: {
        "base_fee": Decimal("2000.00"),
        "rate_per_student_month": Decimal("0.80"),
        "is_pilot_flat_fee": False,
        "pilot_flat_amount": Decimal("0.00"),
        "sms_cost_basis": Decimal("0.02560"),
        "rate_per_sms": Decimal("0.0294"),
    },
    PlanTier.PILOT: {
        "base_fee": Decimal("2500.00"),
        "rate_per_student_month": Decimal("0.00"),
        "is_pilot_flat_fee": True,
        "pilot_flat_amount": Decimal("2500.00"),
        "sms_cost_basis": Decimal("0.02620"),
        "rate_per_sms": Decimal("0.0301"),
    },
    PlanTier.ENTERPRISE: {
        "base_fee": Decimal("3000.00"),
        "rate_per_student_month": Decimal("0.60"),
        "is_pilot_flat_fee": False,
        "pilot_flat_amount": Decimal("0.00"),
        "sms_cost_basis": Decimal("0.02400"),
        "rate_per_sms": Decimal("0.0276"),
    },
}


def get_or_create_subscription(tenant: Tenant) -> TenantSubscription:
    subscription = getattr(tenant, "subscription", None)
    if subscription is None:
        subscription, _ = TenantSubscription.objects.get_or_create(
            tenant=tenant,
            defaults={"plan_tier": PlanTier.FREE},
        )
    return subscription


def update_subscription(
    tenant: Tenant,
    *,
    operator: str,
    plan_tier: str | None = None,
    apply_plan_defaults: bool = False,
    billing_cycle: str | None = None,
    feature_overrides: dict[str, int | bool | None] | None = None,
    base_fee: Decimal | None = None,
    rate_per_student_month: Decimal | None = None,
    infra_cost_basis_monthly: Decimal | None = None,
    infra_margin_percent: Decimal | None = None,
    include_hosting_fee: bool | None = None,
    sms_package: int | None = None,
    sms_cost_basis: Decimal | None = None,
    sms_margin_percent: Decimal | None = None,
    rate_per_sms: Decimal | None = None,
    currency: str | None = None,
) -> TenantSubscription:
    subscription = get_or_create_subscription(tenant)
    changes = {}

    if plan_tier:
        old_plan = subscription.plan_tier
        subscription.plan_tier = plan_tier
        changes["plan_tier"] = {"old": old_plan, "new": plan_tier}
        if plan_tier in TIER_RATE_DEFAULTS:
            defaults = TIER_RATE_DEFAULTS[plan_tier]
            for field, value in defaults.items():
                setattr(subscription, field, value)
        if apply_plan_defaults:
            plan_key = plan_tier if plan_tier in PLAN_DEFAULTS else "free"
            subscription.features = dict(PLAN_DEFAULTS[plan_key])
            changes["features_reset"] = plan_key

    if billing_cycle is not None:
        if billing_cycle not in BillingCycle.values:
            raise ValueError(f"Unsupported billing cycle: {billing_cycle}")
        if subscription.billing_cycle != billing_cycle:
            changes["billing_cycle"] = {
                "old": subscription.billing_cycle,
                "new": billing_cycle,
            }
            subscription.billing_cycle = billing_cycle

    if feature_overrides:
        allowed_features = set(PLAN_DEFAULTS["free"])
        unknown_features = set(feature_overrides) - allowed_features
        if unknown_features:
            raise ValueError(
                "Unsupported subscription feature override(s): "
                + ", ".join(sorted(unknown_features))
            )
        features = dict(subscription.features or {})
        applied_overrides = {}
        for key, value in feature_overrides.items():
            if value is None:
                continue
            if key.startswith("max_") and int(value) < 0:
                raise ValueError(f"{key} cannot be negative.")
            if features.get(key) != value:
                features[key] = value
                applied_overrides[key] = value
        if applied_overrides:
            subscription.features = features
            changes["feature_overrides"] = applied_overrides

    decimal_updates = (
        ("base_fee", base_fee),
        ("rate_per_student_month", rate_per_student_month),
        ("infra_cost_basis_monthly", infra_cost_basis_monthly),
        ("infra_margin_percent", infra_margin_percent),
        ("sms_cost_basis", sms_cost_basis),
        ("sms_margin_percent", sms_margin_percent),
        ("rate_per_sms", rate_per_sms),
    )
    for field, value in decimal_updates:
        if value is not None:
            if value < 0:
                raise ValueError(f"{field} cannot be negative.")
            changes[field] = {"old": str(getattr(subscription, field)), "new": str(value)}
            setattr(subscription, field, value)

    if include_hosting_fee is not None:
        subscription.include_hosting_fee = include_hosting_fee
        changes["include_hosting_fee"] = include_hosting_fee

    if sms_package is not None:
        credits, unit_cost = SMS_PACKAGES[sms_package]
        subscription.sms_cost_basis = unit_cost
        subscription.rate_per_sms = round(
            unit_cost * (Decimal("1.0") + subscription.sms_margin_percent / Decimal("100")),
            4,
        )
        changes["sms_package"] = {
            "package_price": sms_package,
            "credits": credits,
            "unit_cost": str(unit_cost),
        }

    if sms_margin_percent is not None:
        subscription.rate_per_sms = round(
            subscription.sms_cost_basis
            * (Decimal("1.0") + subscription.sms_margin_percent / Decimal("100")),
            4,
        )

    if currency is not None:
        currency = currency.strip().upper()
        if len(currency) != 3:
            raise ValueError("Currency must be a 3-letter ISO 4217 code.")
        subscription.currency = currency
        changes["currency"] = currency

    if changes:
        subscription.save()
        record_platform_event(
            action="subscription_update",
            tenant_schema=tenant.schema_name,
            detail=f"Subscription updated for '{tenant.schema_name}'.",
            operator=operator,
            metadata={"changes": changes},
        )
    return subscription
