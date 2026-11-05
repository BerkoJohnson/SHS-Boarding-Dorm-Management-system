"""The manual SMS opt-out register that DECISIONS.md D6 requires."""

from django.core.exceptions import ValidationError
from django.utils import timezone

from core.models import SMSOptOut


def _normalize(phone_number):
    # Imported here because core.services.sms imports this module.
    from core.services.sms import normalize_phone_number

    return normalize_phone_number(phone_number)


def record_opt_out(*, phone_number, reason, actor):
    """Silence one number, keeping a single register entry per number."""
    normalized = _normalize(phone_number)
    if not normalized:
        raise ValidationError(
            "Enter a valid phone number in Ghana or international format."
        )
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError("Record why the guardian asked to stop SMS.")

    return SMSOptOut.objects.update_or_create(
        phone_number=normalized,
        defaults={
            "reason": reason[:240],
            "active": True,
            "recorded_by": actor,
            "revoked_at": None,
            "revoked_by": None,
        },
    )[0]


def revoke_opt_out(*, phone_number, actor):
    """Restore consent, leaving the register entry as history."""
    normalized = _normalize(phone_number)
    if not normalized:
        raise ValidationError(
            "Enter a valid phone number in Ghana or international format."
        )

    entry = SMSOptOut.objects.filter(phone_number=normalized, active=True).first()
    if entry is None:
        raise ValidationError(f"{normalized} is not on the opt-out register.")

    entry.active = False
    entry.revoked_at = timezone.now()
    entry.revoked_by = actor
    entry.save(update_fields=("active", "revoked_at", "revoked_by", "updated_at"))
    return entry


def is_opted_out(phone_number):
    normalized = _normalize(phone_number)
    if not normalized:
        return False
    return SMSOptOut.objects.filter(phone_number=normalized, active=True).exists()


def opted_out_numbers(phone_numbers):
    """Return the opted-out subset of an iterable of raw phone numbers."""
    normalized = {
        number
        for number in (_normalize(phone) for phone in phone_numbers)
        if number
    }
    if not normalized:
        return set()
    return set(
        SMSOptOut.objects.filter(
            phone_number__in=normalized, active=True
        ).values_list("phone_number", flat=True)
    )
