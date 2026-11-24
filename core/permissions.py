"""
Role-based authorization and permission decorators for Eden High School staff.

Defines role groupings, the @role_required decorator, and helper checks
for exeat approval and gate logging. All views must use @role_required
to enforce backend access control in addition to template-level UI hiding.
"""
from functools import wraps
from django.core.exceptions import PermissionDenied
from django.contrib import messages
from django.db.models import Q
from django.shortcuts import redirect
from core.models import (
    Dormitory,
    Exeat,
    StaffRole,
    UserProfile,
    get_user_profile,
)


# ---------------------------------------------------------------------------
# Role Groupings — Single source of truth for access tiers
# ---------------------------------------------------------------------------
# These constants define which StaffRole values are allowed for each
# functional area. Templates and views both reference these via the
# context processor (user_profile.role) so changes here cascade everywhere.

# Administration: System config, reports, academic term management
ADMIN_ROLES = (StaffRole.ADMIN, StaffRole.SENIOR_HOUSEMASTER)

# Student registry: school-wide student records and placement
STUDENT_MANAGEMENT_ROLES = ADMIN_ROLES

# Student records: school-wide access for senior staff, house-scoped for house staff
STUDENT_RECORD_ROLES = (
    StaffRole.ADMIN,
    StaffRole.SENIOR_HOUSEMASTER,
    StaffRole.HOUSEMASTER,
    StaffRole.HOUSE_TUTOR,
)

# Roll Call: Conducting dormitory attendance sessions. House tutors may run
# their own house's roll call but cannot approve exeats or use gate controls.
ROLL_CALL_ROLES = (
    StaffRole.ADMIN,
    StaffRole.SENIOR_HOUSEMASTER,
    StaffRole.HOUSEMASTER,
    StaffRole.HOUSE_TUTOR,
)

# Roll-call corrections: house staff request; Housemasters, Senior Housemasters,
# and administrators can review the queue. Only ADMIN_ROLES may decide.
ROLL_CALL_CORRECTION_ROLES = (
    StaffRole.ADMIN,
    StaffRole.SENIOR_HOUSEMASTER,
    StaffRole.HOUSEMASTER,
)

# Gate Operations: School-wide departure/return logging at the main checkpoint
GATE_ROLES = (
    StaffRole.ADMIN,
    StaffRole.GATE_OFFICER,
)

# Exeat Management: Creating and viewing exeat requests
EXEAT_ROLES = (
    StaffRole.ADMIN,
    StaffRole.SENIOR_HOUSEMASTER,
    StaffRole.HOUSEMASTER,
    StaffRole.HOUSE_TUTOR,
    StaffRole.MEDICAL,
    StaffRole.TEACHER,
)

# Exeat Approval: senior staff plus the scoped Medical/Infirmary Lead.
# The Medical role is further restricted by can_approve_exeat_check().
EXEAT_APPROVAL_ROLES = (
    StaffRole.ADMIN,
    StaffRole.SENIOR_HOUSEMASTER,
    StaffRole.HOUSEMASTER,
    StaffRole.MEDICAL,
)

# Housemasters may initiate emergency requests but cannot authorize a general
# emergency override. Medical staff may authorize only medical passes.
EXEAT_OVERRIDE_ROLES = (
    StaffRole.ADMIN,
    StaffRole.SENIOR_HOUSEMASTER,
    StaffRole.MEDICAL,
)

# Exeat Creation: Tutors, Housemasters and Admins (Gate Officers cannot create exeats)
EXEAT_CREATE_ROLES = (
    StaffRole.ADMIN,
    StaffRole.SENIOR_HOUSEMASTER,
    StaffRole.HOUSEMASTER,
    StaffRole.HOUSE_TUTOR,
)

# Conduct & Discipline: Recording infractions
CONDUCT_ROLES = (
    StaffRole.ADMIN,
    StaffRole.SENIOR_HOUSEMASTER,
    StaffRole.HOUSEMASTER,
    StaffRole.HOUSE_TUTOR,
)

DISPUTE_ROLES = (
    StaffRole.ADMIN,
    StaffRole.SENIOR_HOUSEMASTER,
    StaffRole.HOUSEMASTER,
)

# Reports are restricted to administrators, the Senior Housemaster, and
# assigned Housemasters. Housemasters see only their assigned house.
REPORT_ROLES = (
    StaffRole.ADMIN,
    StaffRole.SENIOR_HOUSEMASTER,
    StaffRole.HOUSEMASTER,
)

HOUSEMASTER_ALLOWED_REPORT_TYPES = frozenset(
    {
        "housing",
        "placement_exceptions",
        "room_register",
        "attendance",
        "attendance_league",
        "gate_conflicts",
        "exeats",
        "overdue_register",
        "approval_turnaround",
        "exeat_analytics",
        "movement_concerns",
        "discipline",
        "conduct_normalized",
        "intervention_effectiveness",
        "welfare_infirmary",
        "sms_usage",
    }
)


def can_access_report_type(user, report_type):
    """Return whether the user's role may access a report type."""
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser:
        return True

    profile = get_user_profile(user)
    return (
        not profile
        or profile.role != StaffRole.HOUSEMASTER
        or report_type in HOUSEMASTER_ALLOWED_REPORT_TYPES
    )


def get_house_scope(user):
    """Return the user's house, or None for school-wide administrators."""
    if not user or not user.is_authenticated:
        raise PermissionDenied("An authenticated staff account is required.")

    profile = get_user_profile(user)
    if user.is_superuser or (profile and profile.role in ADMIN_ROLES):
        return None

    housemaster = getattr(user, "housemaster", None)
    if housemaster and housemaster.house_id:
        return housemaster.house

    # Fallback & auto-heal: resolve house from assigned roll-call dormitories
    if profile:
        first_dorm = profile.roll_call_dormitories.select_related("house").first()
        if first_dorm and first_dorm.house:
            if profile.role in (
                StaffRole.HOUSEMASTER,
                StaffRole.SENIOR_HOUSEMASTER,
                StaffRole.HOUSE_TUTOR,
            ):
                from core.models import HouseMaster
                hm = HouseMaster.objects.filter(user=user).first()
                if hm:
                    if not hm.house_id:
                        hm.house = first_dorm.house
                        hm.save(update_fields=["house"])
                else:
                    # Guard against staff_id collisions
                    staff_id_val = user.username
                    if HouseMaster.objects.filter(staff_id=staff_id_val).exists():
                        staff_id_val = f"{user.username}-{user.pk}"
                    HouseMaster.objects.create(
                        user=user,
                        house=first_dorm.house,
                        full_name=f"{user.first_name} {user.last_name}".strip() or user.username,
                        staff_id=staff_id_val,
                        phone_number=profile.phone_number or "+233000000000",
                        is_senior_housemaster=(profile.role == StaffRole.SENIOR_HOUSEMASTER),
                        assigned_dormitory=first_dorm,
                    )
            return first_dorm.house

    raise PermissionDenied(
        "This account must be assigned to a house before accessing house operations."
    )


def get_gate_house_scope(user):
    """Return no house filter for authorized school-wide gate operations."""
    if not user or not user.is_authenticated:
        raise PermissionDenied("An authenticated staff account is required.")

    profile = get_user_profile(user)
    if user.is_superuser or (profile and profile.role in ADMIN_ROLES):
        return None
    if profile and profile.role == StaffRole.GATE_OFFICER:
        return None
    raise PermissionDenied("This account is not authorized for gate operations.")


def filter_queryset_by_house(user, queryset, house_lookup):
    """Restrict a queryset by its house relation for non-privileged staff."""
    house = get_house_scope(user)
    if house is None:
        return queryset
    return queryset.filter(**{house_lookup: house.pk})


def get_roll_call_dormitories(user):
    """Return assigned roll-call dormitories, or None for school-wide staff."""
    if not user or not user.is_authenticated:
        raise PermissionDenied("An authenticated staff account is required.")

    profile = get_user_profile(user)
    if user.is_superuser or (profile and profile.role in ADMIN_ROLES):
        return None
    if profile is None:
        return Dormitory.objects.none()
    return profile.roll_call_dormitories.all()


def filter_queryset_by_roll_call_dormitory(
    user, queryset, dormitory_lookup="dormitory_id"
):
    """Restrict roll-call records to dormitories assigned to the account."""
    dormitories = get_roll_call_dormitories(user)
    if dormitories is None:
        return queryset
    return queryset.filter(
        **{f"{dormitory_lookup}__in": dormitories.values("pk")}
    )


def filter_exeats_for_user(user, queryset):
    """Apply the correct exeat scope, including the medical-only role."""
    profile = get_user_profile(user)
    if profile and profile.role == StaffRole.TEACHER and not user.is_superuser:
        return queryset.filter(
            Q(created_by=user)
            | Q(confirmations__confirmation_type=profile.role.lower())
        ).distinct()
    if profile and profile.role == StaffRole.MEDICAL and not user.is_superuser:
        return queryset.filter(exeat_type=Exeat.ExeatType.MEDICAL)
    if profile and profile.role == StaffRole.GATE_OFFICER and not user.is_superuser:
        return queryset.filter(status=Exeat.Status.APPROVED)
    return filter_queryset_by_house(user, queryset, "student__house_id")


def role_required(*allowed_roles):
    """
    Decorator enforcing that the authenticated user possesses one of the allowed institutional roles.
    Superusers bypass all role checks.

    Usage:
        @role_required(StaffRole.ADMIN, StaffRole.SENIOR_HOUSEMASTER)
        def my_view(request): ...
    """
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect('core:login')
            if request.user.is_superuser:
                return view_func(request, *args, **kwargs)

            profile = get_user_profile(request.user)
            if profile and profile.role in allowed_roles:
                return view_func(request, *args, **kwargs)

            messages.error(
                request,
                "Access denied: You do not have permission to access this area."
            )
            return redirect('core:dashboard')
        return _wrapped_view
    return decorator


def can_approve_exeat_check(user, exeat, profile=None) -> bool:
    """
    Checks if a user has jurisdictional authority to approve or reject a specific exeat.
    
    Rules:
      - Superusers and Senior Housemasters can approve ANY student's exeat.
      - Regular Housemasters can ONLY approve exeats for students residing in their assigned House.
      - The Medical/Infirmary Lead can approve only Medical passes.
      - Tutors and Gate Officers cannot approve exeats.
    """
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser:
        return True

    profile = profile or get_user_profile(user)
    if not profile:
        return False
    if profile.role not in EXEAT_APPROVAL_ROLES:
        return False
    if profile.role == StaffRole.HOUSEMASTER:
        housemaster = getattr(user, "housemaster", None)
        if (
            not housemaster
            or not housemaster.house_id
            or not exeat.student_id
            or exeat.student.house_id != housemaster.house_id
        ):
            return False
    return profile.can_approve_exeat(exeat)


def can_log_gate_check(user) -> bool:
    """
    Check whether a user may record departures/returns.

    Gate-duty enforcement is opt-in.  When enabled, a Gate Officer must have a
    current GateDutyAssignment; administrators remain able to cover the gate so
    a missing roster cannot lock the school out completely.
    """
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser:
        return True

    profile = get_user_profile(user)
    if not profile or not profile.can_log_gate_movement():
        return False
    if profile.is_admin:
        return True
    from core.services.operational import (
        active_gate_assignment,
        gate_duty_enforcement_enabled,
    )

    if not gate_duty_enforcement_enabled():
        return True
    return active_gate_assignment(user) is not None


# ---------------------------------------------------------------------------
# Academic Governance, Timetable & Teaching/Learning Permissions
# ---------------------------------------------------------------------------

TIMETABLE_MANAGEMENT_ROLES = (
    StaffRole.ADMIN,
    StaffRole.ACADEMIC_HEAD,
)

DEPARTMENT_ALLOCATION_ROLES = (
    StaffRole.ADMIN,
    StaffRole.ACADEMIC_HEAD,
    StaffRole.HOD,
)

TEACHING_WORKSPACE_ROLES = (
    StaffRole.ADMIN,
    StaffRole.ACADEMIC_HEAD,
    StaffRole.HOD,
    StaffRole.TEACHER,
)


def is_academic_head_or_admin(user) -> bool:
    """
    Return True if `user` is a System Administrator or the Academic Head
    (authorized to oversee school-wide teaching/learning, timetable generation,
    and yearly Form Master assignments).
    """
    if not user or not getattr(user, "is_authenticated", False):
        return False
    if user.is_superuser:
        return True
    profile = get_user_profile(user)
    return bool(profile and profile.can_oversee_teaching_learning)


def can_manage_timetable(user) -> bool:
    """Return True if `user` can configure bell schedules and trigger timetable generation."""
    return is_academic_head_or_admin(user)


def is_hod_user(user) -> bool:
    """
    Return True if `user` is an HOD (or heads at least one Department),
    an Academic Head, or a System Administrator.
    """
    if not user or not getattr(user, "is_authenticated", False):
        return False
    if is_academic_head_or_admin(user):
        return True
    profile = get_user_profile(user)
    return bool(profile and profile.is_hod)


def can_access_teaching_workspace(user) -> bool:
    """
    Return True if `user` can access the Teaching & Learning workspace
    (Academic Head, HOD, Teacher, or any staff profile with active teaching or
    Form Master assignments).
    """
    if not user or not getattr(user, "is_authenticated", False):
        return False
    if user.is_superuser:
        return True
    profile = get_user_profile(user)
    if not profile:
        return False
    if profile.role in TEACHING_WORKSPACE_ROLES or profile.is_hod:
        return True
    return (
        profile.teaching_classifications.exists()
        or profile.form_master_assignments.filter(is_active=True).exists()
    )

