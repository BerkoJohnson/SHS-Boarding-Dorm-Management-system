"""Serialized gate movement recording for approved exeat passes."""

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from core.models import Exeat, ExeatMovement, ExeatReconciliation
from core.services.exeat_times import (
    gate_night_window_message,
    in_allowed_exeat_window,
)


def log_gate_scan(
    *,
    raw_query,
    officer=None,
    student=None,
    exeat=None,
    scan_result=None,
    gate_station="Main Gate",
):
    """
    Persist an entry in GateScanLog for auditing and repeat-scan detection.
    """
    from core.models import GateScanLog

    if not raw_query:
        return None
    if scan_result is None:
        scan_result = GateScanLog.ScanResult.INVALID_OR_NOT_FOUND
    actor = (
        officer
        if (officer and getattr(officer, "is_authenticated", False))
        else None
    )
    return GateScanLog.objects.create(
        officer=actor,
        student=student,
        exeat=exeat,
        raw_query=str(raw_query).strip()[:255],
        scan_result=scan_result,
        gate_station=gate_station or "Main Gate",
    )


def get_student_last_exeat_summary(student):
    """
    Return the most recent Exeat pass and movement status for a student.
    Useful when a repeat scan occurs and there is no active pass awaiting departure.
    """
    if student is None:
        return None
    return (
        Exeat.objects.filter(student=student)
        .select_related(
            "student",
            "student__house",
            "student__dormitory",
            "student__programme",
            "student__class_group",
            "student__guardian",
            "movement",
        )
        .order_by("-expected_departure", "-created_at")
        .first()
    )


def get_gate_officer_personal_stats(officer, academic_year=None):
    """
    Retrieve personal metrics for a gate officer over the given academic year
    (or overall if no year specified).
    """
    officer_name = officer.get_full_name() or officer.username
    departure_q = Q(departure_recorded_by_user=officer) | Q(
        departure_recorded_by=officer_name
    )
    return_q = Q(return_recorded_by_user=officer) | Q(
        return_recorded_by=officer_name
    )

    qs = ExeatMovement.objects.all()
    if academic_year:
        date_range = (academic_year.start_date, academic_year.end_date)
        qs = qs.filter(
            Q(actual_departure__date__range=date_range)
            | Q(actual_return__date__range=date_range)
        )

    departures_count = qs.filter(
        departure_q, actual_departure__isnull=False
    ).count()
    returns_count = qs.filter(return_q, actual_return__isnull=False).count()
    movements = (
        qs.filter(departure_q | return_q)
        .select_related("exeat", "exeat__student", "exeat__student__house")
        .order_by("-updated_at")
    )
    total_movements = movements.count()

    return {
        "departures_count": departures_count,
        "returns_count": returns_count,
        "total_movements": total_movements,
        "movements": movements,
    }


@transaction.atomic
def record_gate_departure(
    exeat,
    *,
    actor,
    recorded_by,
    at=None,
    reconcile_roll_calls=False,
):
    """Record one departure without allowing a concurrent request to replace it."""
    at = at or timezone.now()
    locked_exeat = Exeat.objects.select_for_update().get(pk=exeat.pk)
    if locked_exeat.status != Exeat.Status.APPROVED:
        raise ValueError("Only approved exeats can have gate departure logged.")
    if ExeatReconciliation.objects.filter(exeat=locked_exeat).exists():
        raise ValueError("This pass has already been reconciled.")
    if at < locked_exeat.expected_departure:
        raise ValueError(
            "Gate departure cannot be logged before the scheduled departure time."
        )
    if not locked_exeat.is_emergency_override and not in_allowed_exeat_window(at):
        raise ValueError(gate_night_window_message())

    movement, _ = ExeatMovement.objects.get_or_create(exeat=locked_exeat)
    movement = ExeatMovement.objects.select_for_update().get(pk=movement.pk)
    if movement.actual_departure is not None:
        return movement, False, 0

    movement.actual_departure = at
    movement.departure_recorded_by = recorded_by
    movement.departure_recorded_by_user = actor
    movement.save()

    reconciled_count = 0
    if reconcile_roll_calls:
        from core.services.roll_call import reconcile_gate_departure_with_roll_calls

        reconciled_count = reconcile_gate_departure_with_roll_calls(
            locked_exeat,
            movement,
        )
    return movement, True, reconciled_count


@transaction.atomic
def record_gate_return(exeat, *, actor, recorded_by, at=None):
    """Record one return, serializing both movement and reconciliation records."""
    at = at or timezone.now()
    locked_exeat = Exeat.objects.select_for_update().get(pk=exeat.pk)
    if locked_exeat.status != Exeat.Status.APPROVED:
        raise ValueError("Only approved exeats can have gate return logged.")

    if ExeatReconciliation.objects.filter(
        exeat=locked_exeat,
        outcome=ExeatReconciliation.Outcome.UNUSED,
    ).exists():
        raise ValueError("Cannot log return for a pass declared unused.")

    reconciliation = (
        ExeatReconciliation.objects.select_for_update()
        .filter(
            exeat=locked_exeat,
            outcome__in=(
                ExeatReconciliation.Outcome.STUDENT_OUT,
                ExeatReconciliation.Outcome.RETURNED,
            ),
        )
        .first()
    )
    if reconciliation is not None:
        if reconciliation.actual_return is not None:
            return reconciliation, False
        reconciliation.actual_return = at
        reconciliation.outcome = ExeatReconciliation.Outcome.RETURNED
        reconciliation.return_recorded_by = actor
        reconciliation.save()
        return reconciliation, True

    movement = (
        ExeatMovement.objects.select_for_update()
        .filter(exeat=locked_exeat)
        .first()
    )
    if movement is None or movement.actual_departure is None:
        return None, False
    if movement.actual_return is not None:
        return movement, False

    movement.actual_return = at
    movement.return_recorded_by = recorded_by
    movement.return_recorded_by_user = actor
    movement.save()
    return movement, True
