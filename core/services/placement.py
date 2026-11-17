"""Boarding room and bunk-bed placement services.

Encapsulates transactional bulk room assignment and room bunk-bed allocation
while enforcing house jurisdiction, dormitory gender alignment, dormitory/room
capacity limits, and double-decker bunk slot uniqueness.
"""

from __future__ import annotations

from typing import Dict, Iterable, List, Optional

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from core.models import (
    DORMITORY_GENDER_BY_STUDENT_GENDER,
    AuditEvent,
    Dormitory,
    DormitoryCapacityException,
    DormitoryRoom,
    House,
    Student,
)
from core.services.occupancy import (
    ACTIVE_ENROLLMENT_STATUSES,
    active_boarders,
    format_bed_label,
)


def _placement_snapshot(student: Student) -> Dict[str, object]:
    return {
        "house": student.house.name if student.house_id and student.house else None,
        "dormitory": (
            student.dormitory.name
            if student.dormitory_id and student.dormitory
            else None
        ),
        "room": student.room.name if student.room_id and student.room else None,
        "bed_number": student.bed_number,
        "bed_label": student.bed_label or None,
    }


def record_placement_audit(
    student: Student,
    *,
    actor=None,
    before: Dict[str, object],
    summary: str,
) -> Optional[AuditEvent]:
    """Record a boarding placement change in ``AuditEvent`` without schema changes."""
    after = _placement_snapshot(student)
    if before == after:
        return None
    return AuditEvent.objects.create(
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        action=AuditEvent.Action.ADMIN_EDIT,
        target_type="StudentPlacement",
        target_id=str(student.pk),
        summary=summary[:255],
        before=before,
        after=after,
    )


def _authorized_dormitory_capacity(dormitory: Dormitory) -> int:
    """Return normal dormitory capacity plus any active time-bound exceptions."""
    now = timezone.now()
    exception_places = sum(
        DormitoryCapacityException.objects.filter(
            dormitory_id=dormitory.pk,
            cancelled_at__isnull=True,
            starts_at__lte=now,
            ends_at__gte=now,
        ).values_list("additional_capacity", flat=True)
    )
    return dormitory.capacity + exception_places


def assign_students_to_room(
    students: Iterable[Student],
    room: DormitoryRoom,
    *,
    house: Optional[House] = None,
    clear_existing_beds: bool = True,
    actor=None,
) -> List[Student]:
    """Assign multiple boarding students in the same house to a dormitory room.

    Args:
        students: Iterable of Student instances to place in ``room``.
        room: Target ``DormitoryRoom`` instance.
        house: Expected ``House`` jurisdiction. Defaults to ``room.dormitory.house``.
        clear_existing_beds: When moving to a different room, clears ``bed_number``
            so beds can be allocated individually or dually afterward. Students
            already in ``room`` retain their current ``bed_number`` unless
            ``clear_existing_beds`` is True and they are being reset.

    Returns:
        List of updated ``Student`` records.

    Raises:
        ValidationError: If any student is ineligible, genders mismatch, or
            dormitory/room capacity would be exceeded. All-or-nothing.
    """
    student_list = list(students)
    if not student_list:
        raise ValidationError("Select at least one boarding student to assign to a room.")

    if room is None or room.dormitory_id is None:
        raise ValidationError("Select a valid dormitory room.")

    target_house = house or room.dormitory.house
    if room.dormitory.house_id != target_house.pk:
        raise ValidationError(
            f"Room '{room.name}' does not belong to {target_house.name}."
        )

    with transaction.atomic():
        locked_room = (
            DormitoryRoom.objects.select_for_update()
            .select_related("dormitory", "dormitory__house")
            .get(pk=room.pk)
        )
        locked_dormitory = Dormitory.objects.select_for_update().get(
            pk=locked_room.dormitory_id
        )
        now = timezone.now()
        list(
            DormitoryCapacityException.objects.select_for_update().filter(
                dormitory_id=locked_dormitory.pk,
                cancelled_at__isnull=True,
                starts_at__lte=now,
                ends_at__gte=now,
            )
        )

        student_ids = [s.pk for s in student_list]
        locked_students = list(
            Student.objects.select_for_update(of=("self",))
            .select_related("house", "dormitory", "room")
            .filter(pk__in=student_ids)
            .order_by("full_name", "admission_no")
        )
        if len(locked_students) != len(set(student_ids)):
            raise ValidationError("One or more selected students could not be found.")

        invalid_names: List[str] = []
        gender_mismatch_names: List[str] = []
        for student in locked_students:
            if (
                student.residency != Student.ResidencyStatus.BOARDING
                or student.status not in ACTIVE_ENROLLMENT_STATUSES
                or student.house_id != target_house.pk
            ):
                invalid_names.append(student.full_name)
                continue
            expected_dorm_gender = DORMITORY_GENDER_BY_STUDENT_GENDER.get(student.gender)
            if locked_dormitory.gender != expected_dorm_gender:
                gender_mismatch_names.append(
                    f"{student.full_name} ({student.get_gender_display()})"
                )

        if invalid_names:
            raise ValidationError(
                "Only active boarding students in this house can be assigned: "
                + ", ".join(invalid_names)
                + "."
            )
        if gender_mismatch_names:
            raise ValidationError(
                f"Gender mismatch for {locked_dormitory.name} "
                f"({locked_dormitory.get_gender_display()}): "
                + ", ".join(gender_mismatch_names)
                + "."
            )

        # Check room capacity excluding students already in this room
        existing_in_room = (
            active_boarders()
            .filter(room_id=locked_room.pk)
            .exclude(pk__in=student_ids)
            .count()
        )
        available_room_places = max(locked_room.capacity - existing_in_room, 0)
        if len(locked_students) > available_room_places:
            raise ValidationError(
                f"{locked_room.name} has {available_room_places} free place(s) "
                f"(capacity {locked_room.capacity}), but {len(locked_students)} "
                f"student(s) were selected."
            )

        # Check dormitory capacity excluding students already in this dormitory
        existing_in_dorm = (
            active_boarders()
            .filter(dormitory_id=locked_dormitory.pk)
            .exclude(pk__in=student_ids)
            .count()
        )
        authorized_dorm_capacity = _authorized_dormitory_capacity(locked_dormitory)
        available_dorm_places = max(authorized_dorm_capacity - existing_in_dorm, 0)
        if len(locked_students) > available_dorm_places:
            raise ValidationError(
                f"{locked_dormitory.name} has {available_dorm_places} free dormitory "
                f"place(s) remaining, but {len(locked_students)} student(s) were selected."
            )

        for student in locked_students:
            before = _placement_snapshot(student)
            moving_room = student.room_id != locked_room.pk
            student.dormitory = locked_dormitory
            student.room = locked_room
            if moving_room or clear_existing_beds:
                if moving_room:
                    student.bed_number = None
            student.full_clean()
            student.save()
            record_placement_audit(
                student,
                actor=actor,
                before=before,
                summary=f"Bulk room assignment for {student.full_name} to {locked_dormitory.name} / {locked_room.name}",
            )

        return locked_students


def allocate_room_beds(
    room: DormitoryRoom,
    bed_assignments: Dict[str, Optional[int]],
    *,
    house: Optional[House] = None,
    actor=None,
) -> List[Student]:
    """Allocate or update bunk bed slot numbers for boarders in ``room``.

    Supports individual bed assignment, dual bunk pairing (Upper + Lower slots of
    the same double-decker bed), and clearing a bed slot (``None``).

    Args:
        room: Target ``DormitoryRoom``.
        bed_assignments: Mapping of ``student_pk`` (str or UUID) to 1-based
            ``bed_number`` (or ``None`` to leave awaiting bed).
        house: Optional house scope check.

    Returns:
        List of updated ``Student`` instances.

    Raises:
        ValidationError: On out-of-range bed numbers, duplicate bed assignments,
            or collisions with existing room occupants.
    """
    if room is None:
        raise ValidationError("Select a valid room.")

    target_house = house or room.dormitory.house
    if room.dormitory.house_id != target_house.pk:
        raise ValidationError(
            f"Room '{room.name}' does not belong to {target_house.name}."
        )

    normalized: Dict[str, Optional[int]] = {}
    for raw_student_id, raw_bed in (bed_assignments or {}).items():
        key = str(raw_student_id).strip()
        if not key:
            continue
        if raw_bed in (None, "", 0, "0"):
            normalized[key] = None
        else:
            try:
                bed_num = int(raw_bed)
            except (TypeError, ValueError):
                raise ValidationError(f"Invalid bed number '{raw_bed}'.")
            if bed_num < 1 or bed_num > room.capacity:
                raise ValidationError(
                    f"Bed slot {bed_num} is outside {room.name}'s capacity (1–{room.capacity})."
                )
            normalized[key] = bed_num

    if not normalized:
        raise ValidationError("No bed assignments were provided.")

    # Check duplicates within the submitted batch
    chosen_beds: Dict[int, str] = {}
    for student_key, bed_num in normalized.items():
        if bed_num is None:
            continue
        if bed_num in chosen_beds:
            label = format_bed_label(bed_num, room.capacity, include_slot=True)
            raise ValidationError(
                f"{label} was selected for more than one student in the same submission."
            )
        chosen_beds[bed_num] = student_key

    with transaction.atomic():
        locked_room = (
            DormitoryRoom.objects.select_for_update()
            .select_related("dormitory", "dormitory__house")
            .get(pk=room.pk)
        )
        room_boarders = list(
            active_boarders()
            .select_for_update(of=("self",))
            .select_related("house", "dormitory", "room")
            .filter(room_id=locked_room.pk, house_id=target_house.pk)
            .order_by("full_name", "admission_no")
        )
        boarder_by_id = {str(s.pk): s for s in room_boarders}

        unknown_ids = [sid for sid in normalized if sid not in boarder_by_id]
        if unknown_ids:
            raise ValidationError(
                "All students being allocated a bed must already be assigned to this room."
            )

        # Check collisions against room boarders not in normalized dict
        untouched_occupied = {
            s.bed_number: s
            for s in room_boarders
            if str(s.pk) not in normalized and s.bed_number is not None
        }
        for student_key, bed_num in normalized.items():
            if bed_num is not None and bed_num in untouched_occupied:
                occupant = untouched_occupied[bed_num]
                label = format_bed_label(bed_num, locked_room.capacity, include_slot=True)
                raise ValidationError(
                    f"{label} is already occupied by {occupant.full_name}."
                )

        # Two-phase update: clear beds first for any students changing slots so
        # swapping bunks between two students in the same room never hits the
        # unique_active_boarder_bed constraint mid-loop.
        to_update: List[Student] = []
        for student_key, new_bed in normalized.items():
            student = boarder_by_id[student_key]
            if student.bed_number != new_bed:
                to_update.append(student)

        if not to_update:
            return room_boarders

        before_by_id = {
            str(student.pk): _placement_snapshot(student) for student in to_update
        }
        try:
            for student in to_update:
                if student.bed_number is not None:
                    Student.objects.filter(pk=student.pk).update(bed_number=None)
                    student.bed_number = None

            for student in to_update:
                student.bed_number = normalized[str(student.pk)]
                student.full_clean()
                student.save()
                record_placement_audit(
                    student,
                    actor=actor,
                    before=before_by_id[str(student.pk)],
                    summary=(
                        f"Bed allocation for {student.full_name} in {locked_room.name}: "
                        f"{student.bed_label or 'unassigned'}"
                    ),
                )
        except IntegrityError as exc:
            raise ValidationError(
                "One of the selected beds was just assigned to another boarder. Please review and try again."
            ) from exc

        return room_boarders


def build_room_bunk_layout(room: DormitoryRoom) -> List[Dict[str, object]]:
    """Build a structured list of double-decker bunks for ``room``.

    Each bunk item represents a physical bed unit (Bed 1, Bed 2, ...) with its
    ``upper`` slot (odd number) and ``lower`` slot (even number, or ``None`` when
    the room capacity is odd and the final unit is a single bed).
    """
    occupants = {
        s.bed_number: s
        for s in active_boarders()
        .select_related("class_group", "programme")
        .filter(room=room, bed_number__isnull=False)
    }
    bunks: List[Dict[str, object]] = []
    capacity = room.capacity or 0
    for start_slot in range(1, capacity + 1, 2):
        bunk_number = (start_slot + 1) // 2
        is_single = capacity % 2 != 0 and start_slot == capacity
        upper_slot = {
            "slot_number": start_slot,
            "position": "Single" if is_single else "Upper",
            "label": format_bed_label(start_slot, capacity, include_slot=True),
            "short_label": format_bed_label(start_slot, capacity, include_slot=False),
            "occupant": occupants.get(start_slot),
        }
        lower_slot = None
        if not is_single and (start_slot + 1) <= capacity:
            even_slot = start_slot + 1
            lower_slot = {
                "slot_number": even_slot,
                "position": "Lower",
                "label": format_bed_label(even_slot, capacity, include_slot=True),
                "short_label": format_bed_label(even_slot, capacity, include_slot=False),
                "occupant": occupants.get(even_slot),
            }
        bunks.append(
            {
                "bunk_number": bunk_number,
                "is_single": is_single,
                "upper": upper_slot,
                "lower": lower_slot,
                "both_free": (
                    upper_slot["occupant"] is None
                    and lower_slot is not None
                    and lower_slot["occupant"] is None
                ),
            }
        )
    return bunks
