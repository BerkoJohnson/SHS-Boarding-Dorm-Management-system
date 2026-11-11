"""Role-scoped cross-workflow search for authenticated staff."""
from __future__ import annotations

from django.db.models import Q

from core.api.base import api_endpoint, success
from core.api.serializers import (
    dormitory_payload,
    exeat_summary,
    house_payload,
    student_summary,
)
from core.api.views.conduct import _conduct_payload, _conduct_queryset
from core.models import Dormitory, Exeat, House, StaffRole, Student
from core.permissions import (
    ADMIN_ROLES,
    CONDUCT_ROLES,
    EXEAT_ROLES,
    STUDENT_RECORD_ROLES,
    filter_exeats_for_user,
    filter_queryset_by_house,
)

SEARCH_ROLES = tuple(dict.fromkeys((*EXEAT_ROLES, *CONDUCT_ROLES, StaffRole.GATE_OFFICER)))


@api_endpoint(["GET"], roles=SEARCH_ROLES)
def global_search(request):
    query = (request.GET.get("q") or "").strip()
    empty = {
        "students": [],
        "exeats": [],
        "houses": [],
        "dormitories": [],
        "conduct_records": [],
    }
    if len(query) < 2:
        return success(
            request,
            {
                "query": query,
                "is_short": True,
                **empty,
                "counts": {key: 0 for key in empty},
                "total_results": 0,
            },
        )

    user = request.api_user
    role = getattr(getattr(user, "profile", None), "role", None)
    results = {**empty, "query": query, "is_short": False}

    student_roles = (*STUDENT_RECORD_ROLES, StaffRole.HOUSE_TUTOR)
    if role in student_roles or user.is_superuser:
        students = Student.objects.filter(
            Q(full_name__icontains=query)
            | Q(admission_no__icontains=query)
            | Q(index_number__icontains=query)
        ).select_related(
            "programme",
            "house",
            "dormitory",
            "room",
            "class_group",
            "guardian",
            "secondary_guardian",
        )
        students = filter_queryset_by_house(user, students, "house_id")
        results["students"] = [
            student_summary(request, row) for row in students[:5]
        ]

    if role in EXEAT_ROLES or user.is_superuser:
        exeats = filter_exeats_for_user(
            user,
            Exeat.objects.select_related(
                "student",
                "student__house",
                "student__dormitory",
                "student__class_group",
                "academic_term",
                "movement",
                "reconciliation",
            ).filter(
                Q(exeat_number__icontains=query)
                | Q(destination__icontains=query)
                | Q(student__full_name__icontains=query)
                | Q(student__admission_no__icontains=query)
                | Q(student__index_number__icontains=query)
            ).order_by("-created_at"),
        )
        results["exeats"] = [exeat_summary(row) for row in exeats[:5]]

    if role in ADMIN_ROLES or user.is_superuser:
        houses = filter_queryset_by_house(
            user,
            House.objects.filter(name__icontains=query).order_by(
                "display_order", "name"
            ),
            "pk",
        )
        results["houses"] = [house_payload(row) for row in houses[:4]]
        dormitories = filter_queryset_by_house(
            user,
            Dormitory.objects.select_related("house")
            .filter(Q(name__icontains=query) | Q(house__name__icontains=query))
            .order_by("house__display_order", "house__name", "name"),
            "house_id",
        )
        results["dormitories"] = [
            dormitory_payload(row) for row in dormitories[:4]
        ]

    if role in CONDUCT_ROLES or user.is_superuser:
        conduct = _conduct_queryset(user).filter(
            Q(offense__icontains=query)
            | Q(student__full_name__icontains=query)
            | Q(action_taken__icontains=query)
        ).order_by("-created_at")
        results["conduct_records"] = [
            _conduct_payload(request, row) for row in conduct[:5]
        ]

    results["counts"] = {
        key: len(value)
        for key, value in results.items()
        if key in empty
    }
    results["total_results"] = sum(results["counts"].values())
    return success(request, results)
