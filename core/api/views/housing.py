"""School-wide dormitory occupancy and placement health."""
from __future__ import annotations

from django.db.models import Count, F, Prefetch, Q, Sum
from django.utils import timezone

from core.api.base import api_endpoint, paginate, success
from core.models import (
    Dormitory,
    DormitoryCapacityException,
    DormitoryRoom,
    House,
    StaffRole,
    Student,
)
from core.permissions import SCHOOL_WIDE_BOARDING_ROLES
from core.services.occupancy import ACTIVE_ENROLLMENT_STATUSES


def _room_payload(room):
    occupancy = (
        round(room.boarder_count / room.capacity * 100, 1)
        if room.capacity
        else 0
    )
    return {
        "id": str(room.pk),
        "name": room.name,
        "capacity": room.capacity,
        "boarders": room.boarder_count,
        "remaining_capacity": max(room.capacity - room.boarder_count, 0),
        "over_capacity": max(room.boarder_count - room.capacity, 0),
        "occupancy_rate": occupancy,
    }


def _dormitory_payload(dormitory):
    exceptions = list(dormitory.active_capacity_exceptions)
    exception_capacity = sum(
        exception.additional_capacity for exception in exceptions
    )
    authorized_capacity = dormitory.capacity + exception_capacity
    occupancy = (
        round(dormitory.boarder_count / authorized_capacity * 100, 1)
        if authorized_capacity
        else 0
    )
    return {
        "id": str(dormitory.pk),
        "name": dormitory.name,
        "gender": dormitory.gender,
        "gender_display": dormitory.get_gender_display(),
        "capacity": dormitory.capacity,
        "authorized_capacity": authorized_capacity,
        "exception_capacity": exception_capacity,
        "boarders": dormitory.boarder_count,
        "unassigned_room_boarders": dormitory.unassigned_room_boarders,
        "remaining_capacity": max(authorized_capacity - dormitory.boarder_count, 0),
        "over_capacity": max(dormitory.boarder_count - authorized_capacity, 0),
        "occupancy_rate": occupancy,
        "uses_capacity_exception": (
            exception_capacity > 0 and dormitory.boarder_count > dormitory.capacity
        ),
        "active_capacity_exceptions": [
            {
                "id": str(exception.pk),
                "additional_capacity": exception.additional_capacity,
                "starts_at": exception.starts_at.isoformat(),
                "ends_at": exception.ends_at.isoformat(),
                "reason": exception.reason,
            }
            for exception in exceptions
        ],
        "rooms": [_room_payload(room) for room in dormitory.rooms.all()],
    }


def _house_payload(house):
    dormitories = list(house.dormitories.all())
    dormitory_payloads = [_dormitory_payload(row) for row in dormitories]
    normal_capacity = sum(row.capacity for row in dormitories)
    capacity = sum(row["authorized_capacity"] for row in dormitory_payloads)
    housed_boarders = sum(row["boarders"] for row in dormitory_payloads)
    unplaced_boarders = max(house.boarder_count - housed_boarders, 0)
    occupancy = (
        round(housed_boarders / capacity * 100, 1) if capacity else 0
    )
    attention = []
    over_capacity = [
        row["name"]
        for row in dormitory_payloads
        if row["over_capacity"]
    ]
    near_capacity = [
        row["name"]
        for row in dormitory_payloads
        if not row["over_capacity"]
        and row["authorized_capacity"]
        and row["occupancy_rate"] >= 90
    ]
    has_housemaster = bool(house.housemasters.all())
    if not has_housemaster:
        attention.append("No housemaster assigned")
    if not dormitories:
        attention.append("No dormitories configured")
    if unplaced_boarders:
        attention.append(
            f"{unplaced_boarders} boarder(s) without a matching dormitory placement"
        )
    if over_capacity:
        attention.append(f'Over capacity: {", ".join(over_capacity)}')
    if near_capacity:
        attention.append(f'Near capacity: {", ".join(near_capacity)}')
    critical = bool(over_capacity or not has_housemaster)
    return {
        "id": str(house.pk),
        "name": house.name,
        "display_order": house.display_order,
        "boarders": house.boarder_count,
        "housed_boarders": housed_boarders,
        "unplaced_boarders": unplaced_boarders,
        "normal_capacity": normal_capacity,
        "capacity": capacity,
        "exception_capacity": capacity - normal_capacity,
        "occupancy_rate": occupancy,
        "has_housemaster": has_housemaster,
        "is_critical": critical,
        "health": "Critical" if critical else "Needs attention" if attention else "Healthy",
        "attention_items": attention,
        "dormitories": dormitory_payloads,
    }


@api_endpoint(["GET"], roles=SCHOOL_WIDE_BOARDING_ROLES)
def housing_overview(request):
    now = timezone.now()
    active_exceptions = DormitoryCapacityException.objects.filter(
        cancelled_at__isnull=True,
        starts_at__lte=now,
        ends_at__gte=now,
    )
    rooms = DormitoryRoom.objects.annotate(
        boarder_count=Count(
            "students",
            filter=Q(
                students__residency=Student.ResidencyStatus.BOARDING,
                students__status__in=ACTIVE_ENROLLMENT_STATUSES,
            ),
        )
    ).order_by("name")
    dormitories = Dormitory.objects.annotate(
        boarder_count=Count(
            "boarders",
            filter=Q(
                boarders__residency=Student.ResidencyStatus.BOARDING,
                boarders__status__in=ACTIVE_ENROLLMENT_STATUSES,
            ),
        ),
        unassigned_room_boarders=Count(
            "boarders",
            filter=Q(
                boarders__residency=Student.ResidencyStatus.BOARDING,
                boarders__status__in=ACTIVE_ENROLLMENT_STATUSES,
                boarders__room__isnull=True,
            ),
            distinct=True,
        ),
    ).prefetch_related(
        Prefetch("rooms", queryset=rooms),
        Prefetch(
            "capacity_exceptions",
            queryset=active_exceptions,
            to_attr="active_capacity_exceptions",
        ),
    )
    houses = House.objects.annotate(
        boarder_count=Count(
            "students",
            filter=Q(
                students__residency=Student.ResidencyStatus.BOARDING,
                students__status__in=ACTIVE_ENROLLMENT_STATUSES,
            ),
            distinct=True,
        )
    ).prefetch_related(
        Prefetch("dormitories", queryset=dormitories),
        "housemasters",
    ).order_by("display_order", "name")
    all_houses = list(houses)
    house_payloads = [_house_payload(house) for house in all_houses]

    boarders = Student.objects.filter(
        residency=Student.ResidencyStatus.BOARDING,
        status__in=ACTIVE_ENROLLMENT_STATUSES,
    )
    total_boarders = boarders.count()
    unplaced_boarders = boarders.filter(
        Q(house__isnull=True)
        | Q(dormitory__isnull=True)
        | ~Q(dormitory__house_id=F("house_id"))
    ).count()
    normal_capacity = Dormitory.objects.aggregate(total=Sum("capacity"))["total"] or 0
    exception_capacity = sum(
        row.additional_capacity for row in active_exceptions
    )
    capacity = normal_capacity + exception_capacity
    housed_boarders = max(total_boarders - unplaced_boarders, 0)
    occupancy = round(housed_boarders / capacity * 100, 1) if capacity else 0

    def serialize_house(house):
        return house_payloads_by_id[str(house.pk)]

    house_payloads_by_id = {payload["id"]: payload for payload in house_payloads}
    items, pagination = paginate(request, houses, serialize_house)
    return success(
        request,
        {
            "summary": {
                "total_boarders": total_boarders,
                "unplaced_boarders": unplaced_boarders,
                "housed_boarders": housed_boarders,
                "normal_capacity": normal_capacity,
                "exception_capacity": exception_capacity,
                "capacity": capacity,
                "occupancy_rate": occupancy,
                "attention_houses": sum(
                    bool(payload["attention_items"]) for payload in house_payloads
                ),
            },
            "houses": items,
        },
        pagination=pagination,
    )
