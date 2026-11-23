from __future__ import annotations

import hashlib
import hmac
import json
import logging
import re
from datetime import datetime

import requests
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django_pgschemas.schema import get_current_schema

from core.models import (
    Exeat,
    GroupSMSCampaign,
    HouseMaster,
    Student,
    WhatsAppConfiguration,
    WhatsAppDelivery,
)
from core.services.sms import normalize_phone_number

logger = logging.getLogger(__name__)

_EXEAT_EVENT_LABELS = {
    WhatsAppDelivery.EventType.REQUESTED: "awaiting approval",
    WhatsAppDelivery.EventType.APPROVED: "approved",
    WhatsAppDelivery.EventType.REJECTED: "not approved",
    WhatsAppDelivery.EventType.DEPARTURE: "departed school",
    WhatsAppDelivery.EventType.RETURN: "returned to school",
    WhatsAppDelivery.EventType.OVERDUE: "overdue",
    WhatsAppDelivery.EventType.CANCELLED: "cancelled",
}
_META_STATUS_MAP = {
    "sent": WhatsAppDelivery.Status.SENT,
    "delivered": WhatsAppDelivery.Status.DELIVERED,
    "read": WhatsAppDelivery.Status.READ,
    "failed": WhatsAppDelivery.Status.FAILED,
}
_DELIVERY_STATUS_ORDER = {
    WhatsAppDelivery.Status.QUEUED: 0,
    WhatsAppDelivery.Status.PROCESSING: 1,
    WhatsAppDelivery.Status.SENT: 2,
    WhatsAppDelivery.Status.FAILED: 2,
    WhatsAppDelivery.Status.DELIVERED: 3,
    WhatsAppDelivery.Status.READ: 4,
}


class WhatsAppAPIError(RuntimeError):
    """A sanitized error returned while sending a Cloud API template message."""


def whatsapp_configuration_errors() -> list[str]:
    required_settings = (
        "WHATSAPP_ACCESS_TOKEN",
        "WHATSAPP_PHONE_NUMBER_ID",
        "WHATSAPP_APP_SECRET",
        "WHATSAPP_VERIFY_TOKEN",
        "WHATSAPP_GRAPH_API_VERSION",
        "WHATSAPP_EXEAT_TEMPLATE",
        "WHATSAPP_NOTICE_TEMPLATE",
        "WHATSAPP_TEMPLATE_LANGUAGE",
    )
    errors = [
        f"Set {setting_name} in the server environment."
        for setting_name in required_settings
        if not (getattr(settings, setting_name, "") or "").strip()
    ]
    version = (getattr(settings, "WHATSAPP_GRAPH_API_VERSION", "") or "").strip()
    if version and not re.fullmatch(r"v\d+\.\d+", version):
        errors.append("WHATSAPP_GRAPH_API_VERSION must look like vNN.N.")
    if settings.TENANCY_ENABLED:
        allowed_schema = (getattr(settings, "WHATSAPP_TENANT_SCHEMA", "") or "").strip()
        schema = get_current_schema()
        current_schema = getattr(schema, "schema_name", None) if schema else None
        if not allowed_schema:
            errors.append("Set WHATSAPP_TENANT_SCHEMA to the pilot school's schema.")
        elif current_schema != allowed_schema:
            errors.append("WhatsApp is restricted to the configured pilot school.")
    return errors


def _pilot_tenant_schema() -> str | None:
    if not settings.TENANCY_ENABLED:
        return None
    schema = get_current_schema()
    schema_name = getattr(schema, "schema_name", None) if schema else None
    if not schema_name or schema_name == "public":
        raise RuntimeError("WhatsApp deliveries must be queued inside a school tenant.")
    if schema_name != getattr(settings, "WHATSAPP_TENANT_SCHEMA", ""):
        raise RuntimeError("WhatsApp is restricted to the configured pilot school.")
    return schema_name


def _enqueue_delivery(
    *,
    exeat: Exeat | None = None,
    campaign: GroupSMSCampaign | None = None,
    event_type: str,
    recipient_name: str,
    phone_number: str,
    template_name: str,
    parameters: list[str],
    dedupe_key: str,
) -> tuple[WhatsAppDelivery, bool]:
    delivery, created = WhatsAppDelivery.objects.get_or_create(
        dedupe_key=dedupe_key,
        defaults={
            "exeat": exeat,
            "campaign": campaign,
            "event_type": event_type,
            "recipient_name": recipient_name,
            "phone_number": phone_number,
            "template_name": template_name,
            "language_code": getattr(
                settings, "WHATSAPP_TEMPLATE_LANGUAGE", "en_US"
            ),
            "template_parameters": parameters,
        },
    )
    if created:
        defer_in_eager = (
            getattr(settings, "CELERY_TASK_ALWAYS_EAGER", False)
            and not getattr(settings, "BACKGROUND_JOBS_ENABLED", False)
            and getattr(settings, "SMS_DEFER_DISPATCH_IN_EAGER_MODE", False)
        )
        if not defer_in_eager:
            from core.tasks import send_whatsapp_delivery_task

            schema_name = _pilot_tenant_schema()
            transaction.on_commit(
                lambda delivery_id=str(delivery.pk), schema=schema_name: (
                    send_whatsapp_delivery_task.apply_async(
                        args=[delivery_id],
                        kwargs={"tenant_schema": schema},
                    )
                )
            )
    return delivery, created


def _exeat_parameters(exeat: Exeat, name: str, event_type: str) -> list[str]:
    return [
        (name or "Parent").strip() or "Parent",
        exeat.student.full_name,
        _EXEAT_EVENT_LABELS[event_type],
        exeat.exeat_number,
        timezone.localtime(exeat.expected_return).strftime("%d %b %Y %H:%M"),
    ]


def enqueue_exeat_event_whatsapp(
    exeat: Exeat,
    event_type: str,
    *,
    occurrence_key: str = "",
) -> list[WhatsAppDelivery]:
    if event_type not in _EXEAT_EVENT_LABELS:
        raise ValueError(f"Unsupported WhatsApp exeat event: {event_type}")
    if not WhatsAppConfiguration.is_enabled():
        return []

    _pilot_tenant_schema()
    recipients: dict[str, str] = {}
    if exeat.student_id:
        student = (
            Student.objects.select_related(
                "guardian",
                "secondary_guardian",
            )
            .filter(pk=exeat.student_id)
            .first()
        )
        if student is not None:
            for guardian in (student.guardian, student.secondary_guardian):
                if guardian is None or not guardian.whatsapp_opt_in:
                    continue
                phone = normalize_phone_number(guardian.phone_number)
                if phone:
                    recipients.setdefault(phone, guardian.full_name)
            if student.house_id:
                housemasters = HouseMaster.objects.filter(
                    house_id=student.house_id,
                    is_senior_housemaster=False,
                    user__profile__whatsapp_opt_in=True,
                ).select_related("user__profile")
                for housemaster in housemasters:
                    profile = housemaster.user.profile
                    phone = normalize_phone_number(profile.phone_number)
                    if phone:
                        recipients.setdefault(
                            phone,
                            housemaster.full_name
                            or housemaster.user.get_full_name()
                            or housemaster.user.get_username(),
                        )

    deliveries = []
    template_name = getattr(settings, "WHATSAPP_EXEAT_TEMPLATE", "school_exeat_update")
    for phone, name in recipients.items():
        delivery, _created = _enqueue_delivery(
            exeat=exeat,
            event_type=event_type,
            recipient_name=name,
            phone_number=phone,
            template_name=template_name,
            parameters=_exeat_parameters(exeat, name, event_type),
            dedupe_key=(
                f"whatsapp:exeat:{event_type}:{exeat.pk}:{phone}:{occurrence_key}"
            ),
        )
        deliveries.append(delivery)
    return deliveries


def _group_campaign_students(campaign: GroupSMSCampaign):
    students = Student.objects.filter(
        status__in=(
            Student.EnrollmentStatus.ENROLLED,
            Student.EnrollmentStatus.APPROVED,
            Student.EnrollmentStatus.IN_PROGRESS,
        ),
    ).filter(
        Q(guardian__whatsapp_opt_in=True)
        | Q(secondary_guardian__whatsapp_opt_in=True)
    ).select_related("guardian", "secondary_guardian")
    if campaign.scope in (
        GroupSMSCampaign.Scope.HOUSE,
        GroupSMSCampaign.Scope.FORM_IN_HOUSE,
    ):
        students = students.filter(house=campaign.house)
    if campaign.scope in (
        GroupSMSCampaign.Scope.FORM,
        GroupSMSCampaign.Scope.FORM_IN_HOUSE,
    ):
        students = students.filter(class_group__name__startswith=campaign.form)
    else:
        students = students.filter(residency=Student.ResidencyStatus.BOARDING)
    return students.order_by("full_name")


def enqueue_group_campaign_whatsapp(
    campaign: GroupSMSCampaign,
) -> list[WhatsAppDelivery]:
    if (
        campaign.status != GroupSMSCampaign.Status.APPROVED
        or not WhatsAppConfiguration.is_enabled()
    ):
        return []
    _pilot_tenant_schema()

    recipients: dict[str, str] = {}
    for student in _group_campaign_students(campaign):
        for guardian in (student.guardian, student.secondary_guardian):
            if guardian is None or not guardian.whatsapp_opt_in:
                continue
            phone = normalize_phone_number(guardian.phone_number)
            if phone:
                recipients.setdefault(
                    phone,
                    guardian.full_name or f"Guardian of {student.full_name}",
                )

    deliveries = []
    template_name = getattr(settings, "WHATSAPP_NOTICE_TEMPLATE", "school_notice")
    for phone, name in recipients.items():
        delivery, _created = _enqueue_delivery(
            campaign=campaign,
            event_type=WhatsAppDelivery.EventType.GROUP,
            recipient_name=name,
            phone_number=phone,
            template_name=template_name,
            parameters=[name, campaign.message],
            dedupe_key=f"whatsapp:group:{campaign.pk}:{phone}",
        )
        deliveries.append(delivery)
    return deliveries


def _template_payload(delivery: WhatsAppDelivery) -> dict:
    return {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": delivery.phone_number.lstrip("+"),
        "type": "template",
        "template": {
            "name": delivery.template_name,
            "language": {"code": delivery.language_code},
            "components": [
                {
                    "type": "body",
                    "parameters": [
                        {"type": "text", "text": str(value)}
                        for value in delivery.template_parameters
                    ],
                }
            ],
        },
    }


def send_whatsapp_template(delivery: WhatsAppDelivery) -> str:
    errors = whatsapp_configuration_errors()
    if errors:
        raise WhatsAppAPIError("; ".join(errors))
    version = settings.WHATSAPP_GRAPH_API_VERSION.strip()
    phone_number_id = settings.WHATSAPP_PHONE_NUMBER_ID.strip()
    url = f"https://graph.facebook.com/{version}/{phone_number_id}/messages"
    try:
        response = requests.post(
            url,
            headers={
                "Authorization": f"Bearer {settings.WHATSAPP_ACCESS_TOKEN}",
                "Content-Type": "application/json",
            },
            json=_template_payload(delivery),
            timeout=15,
        )
    except requests.RequestException as error:
        raise WhatsAppAPIError("The WhatsApp Cloud API request failed.") from error
    if not response.ok:
        detail = ""
        try:
            response_payload = response.json()
        except ValueError:
            response_payload = None
        error_payload = (
            response_payload.get("error")
            if isinstance(response_payload, dict)
            else None
        )
        if isinstance(error_payload, dict) and error_payload.get("message"):
            detail = f" {str(error_payload['message'])[:500]}"
        raise WhatsAppAPIError(
            f"WhatsApp Cloud API returned HTTP {response.status_code}.{detail}"
        )
    try:
        payload = response.json()
    except ValueError as error:
        raise WhatsAppAPIError("WhatsApp Cloud API returned invalid JSON.") from error
    messages = payload.get("messages") if isinstance(payload, dict) else None
    message_id = (
        messages[0].get("id")
        if isinstance(messages, list)
        and messages
        and isinstance(messages[0], dict)
        else None
    )
    if not message_id:
        raise WhatsAppAPIError(
            "WhatsApp Cloud API response did not contain a message identifier."
        )
    return str(message_id)


def verify_webhook_signature(raw_body: bytes, signature_header: str) -> bool:
    secret = (getattr(settings, "WHATSAPP_APP_SECRET", "") or "").encode()
    if not secret or not signature_header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(secret, raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header)


def process_webhook_statuses(payload: dict) -> int:
    updated = 0
    entries = payload.get("entry", [])
    if not isinstance(entries, list):
        return updated
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        changes = entry.get("changes", [])
        if not isinstance(changes, list):
            continue
        for change in changes:
            value = change.get("value", {}) if isinstance(change, dict) else {}
            statuses = value.get("statuses", []) if isinstance(value, dict) else []
            if not isinstance(statuses, list):
                continue
            for status_data in statuses:
                if not isinstance(status_data, dict):
                    continue
                provider_reference = status_data.get("id")
                status = _META_STATUS_MAP.get(status_data.get("status"))
                if not provider_reference or status is None:
                    continue
                delivery = WhatsAppDelivery.objects.filter(
                    provider_reference=provider_reference
                ).first()
                if delivery is None:
                    logger.info(
                        "WhatsApp webhook referenced an unknown message ID %s",
                        provider_reference,
                    )
                    continue
                if (
                    delivery.status in (
                        WhatsAppDelivery.Status.DELIVERED,
                        WhatsAppDelivery.Status.READ,
                    )
                    and status == WhatsAppDelivery.Status.FAILED
                ) or (
                    delivery.status == WhatsAppDelivery.Status.FAILED
                    and status != WhatsAppDelivery.Status.FAILED
                ) or (
                    status != WhatsAppDelivery.Status.FAILED
                    and _DELIVERY_STATUS_ORDER[status]
                    < _DELIVERY_STATUS_ORDER.get(delivery.status, 0)
                ):
                    continue
                delivery.status = status
                delivery.provider_reference = provider_reference
                updated_at = timezone.now()
                fields = ["status", "updated_at"]
                timestamp = status_data.get("timestamp")
                try:
                    occurred_at = datetime.fromtimestamp(
                        int(timestamp), tz=timezone.get_current_timezone()
                    )
                except (TypeError, ValueError, OverflowError):
                    occurred_at = updated_at
                if status in (
                    WhatsAppDelivery.Status.SENT,
                    WhatsAppDelivery.Status.DELIVERED,
                    WhatsAppDelivery.Status.READ,
                ):
                    delivery.sent_at = max(
                        filter(None, (delivery.sent_at, occurred_at))
                    )
                    fields.append("sent_at")
                if status in (
                    WhatsAppDelivery.Status.DELIVERED,
                    WhatsAppDelivery.Status.READ,
                ):
                    delivery.delivered_at = max(
                        filter(None, (delivery.delivered_at, occurred_at))
                    )
                    fields.append("delivered_at")
                if status == WhatsAppDelivery.Status.READ:
                    delivery.read_at = max(
                        filter(None, (delivery.read_at, occurred_at))
                    )
                    fields.append("read_at")
                if status == WhatsAppDelivery.Status.FAILED:
                    delivery.last_error = json.dumps(status_data.get("errors", []))[:4000]
                    fields.append("last_error")
                delivery.save(update_fields=fields)
                updated += 1
    return updated
