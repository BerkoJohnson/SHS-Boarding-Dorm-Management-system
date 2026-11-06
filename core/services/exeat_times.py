"""School-local time window for exeat schedules and gate departures."""

from zoneinfo import ZoneInfo

from django.conf import settings
from django.utils import timezone


def exeat_timezone():
    return ZoneInfo(getattr(settings, "EXEAT_TIME_ZONE", settings.TIME_ZONE))


def in_allowed_exeat_window(value):
    """Return whether a datetime falls within the configured local-hour window."""
    if value is None:
        return False
    zone = exeat_timezone()
    if timezone.is_naive(value):
        value = timezone.make_aware(value, zone)
    hour = timezone.localtime(value, zone).hour
    return (
        getattr(settings, "EXEAT_ALLOWED_START_HOUR", 5)
        <= hour
        < getattr(settings, "EXEAT_ALLOWED_END_HOUR", 18)
    )


def exeat_window_label():
    start = getattr(settings, "EXEAT_ALLOWED_START_HOUR", 5)
    end = getattr(settings, "EXEAT_ALLOWED_END_HOUR", 18)
    return f"{start:02d}:00-{end:02d}:00"


def night_window_message():
    start = getattr(settings, "EXEAT_ALLOWED_START_HOUR", 5)
    end = getattr(settings, "EXEAT_ALLOWED_END_HOUR", 18)
    return (
        "Exeat departures and returns must be scheduled at or after "
        f"{start:02d}:00 and before {end:02d}:00 school time. Reschedule this "
        "pass within those hours, or use the documented emergency override "
        "if the departure must proceed tonight."
    )


def gate_night_window_message():
    start = getattr(settings, "EXEAT_ALLOWED_START_HOUR", 5)
    end = getattr(settings, "EXEAT_ALLOWED_END_HOUR", 18)
    return (
        "Gate departures can only be logged at or after "
        f"{start:02d}:00 and before {end:02d}:00 school time. Use the documented "
        "emergency override workflow if the student must leave outside those hours."
    )
