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
from tenancy.entitlements import feature_enabled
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
# These constants define which official StaffRole values may use each
# functional area. Active-workspace routing separately scopes multi-role users.

# Administration: System config, reports, academic term management
ADMIN_ROLES = (StaffRole.ADMIN, StaffRole.SENIOR_HOUSEMASTER)

# Student registry: school-wide student records and placement
STUDENT_MANAGEMENT_ROLES = ADMIN_ROLES
STUDENT_REGISTRY_ROLES = (*STUDENT_MANAGEMENT_ROLES, StaffRole.ACADEMIC_HEAD)

# Student records: school-wide access for senior staff, house-scoped for house staff
STUDENT_RECORD_ROLES = (
    StaffRole.ADMIN,
    StaffRole.SENIOR_HOUSEMASTER,
    StaffRole.HOUSEMASTER,
    StaffRole.HOUSE_TUTOR,
    StaffRole.ACADEMIC_HEAD,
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

# Exeat Creation: Tutors, Housemasters, Admins, Teachers, and Form Masters can apply on behalf of students.
# Only EXEAT_APPROVAL_ROLES (Admins, Senior Housemasters, Housemasters, Medical) may approve.
EXEAT_CREATE_ROLES = (
    StaffRole.ADMIN,
    StaffRole.SENIOR_HOUSEMASTER,
    StaffRole.HOUSEMASTER,
    StaffRole.HOUSE_TUTOR,
    StaffRole.TEACHER,
    StaffRole.FORM_MASTER,
)

# Conduct & Discipline: Recording infractions
CONDUCT_ROLES = (
    StaffRole.ADMIN,
    StaffRole.SENIOR_HOUSEMASTER,
    StaffRole.HOUSEMASTER,
    StaffRole.HOUSE_TUTOR,
)
CONDUCT_MANAGEMENT_ROLES = (*CONDUCT_ROLES, StaffRole.ACADEMIC_HEAD)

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
        or not profile.has_role(StaffRole.HOUSEMASTER)
        or profile.has_role(StaffRole.ADMIN, StaffRole.SENIOR_HOUSEMASTER)
        or report_type in HOUSEMASTER_ALLOWED_REPORT_TYPES
    )


def get_house_scope(user, *, school_wide_roles=()):
    """Return the user's house, or None for school-wide authorized staff."""
    if not user or not user.is_authenticated:
        raise PermissionDenied("An authenticated staff account is required.")

    profile = get_user_profile(user)
    if (
        user.is_superuser
        or (profile and profile.has_role(*ADMIN_ROLES))
        or (
            profile
            and school_wide_roles
            and profile.has_role(*school_wide_roles)
        )
        or (
            profile
            and profile.role in (StaffRole.TEACHER, StaffRole.FORM_MASTER)
            and not getattr(user, "housemaster", None)
            and not profile.has_role(
                StaffRole.HOUSEMASTER,
                StaffRole.SENIOR_HOUSEMASTER,
                StaffRole.HOUSE_TUTOR,
            )
        )
    ):
        return None

    housemaster = getattr(user, "housemaster", None)
    if housemaster and housemaster.house_id:
        return housemaster.house

    # Fallback & auto-heal: resolve house from assigned roll-call dormitories
    if profile:
        first_dorm = profile.roll_call_dormitories.select_related("house").first()
        if first_dorm and first_dorm.house:
            if profile.has_role(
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
                        is_senior_housemaster=profile.has_role(StaffRole.SENIOR_HOUSEMASTER),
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
    if user.is_superuser or (profile and profile.has_role(*ADMIN_ROLES)):
        return None
    if profile and profile.role == StaffRole.GATE_OFFICER:
        return None
    raise PermissionDenied("This account is not authorized for gate operations.")


def filter_queryset_by_house(
    user, queryset, house_lookup, *, school_wide_roles=()
):
    """Restrict a queryset by its house relation for non-privileged staff."""
    house = get_house_scope(user, school_wide_roles=school_wide_roles)
    if house is None:
        return queryset
    return queryset.filter(**{house_lookup: house.pk})


def get_roll_call_dormitories(user):
    """Return assigned roll-call dormitories, or None for school-wide staff."""
    if not user or not user.is_authenticated:
        raise PermissionDenied("An authenticated staff account is required.")

    profile = get_user_profile(user)
    if user.is_superuser or (profile and profile.has_role(*ADMIN_ROLES)):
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
    if (
        profile
        and not user.is_superuser
        and not profile.has_role(
            *ADMIN_ROLES,
            StaffRole.SENIOR_HOUSEMASTER,
            StaffRole.HOUSEMASTER,
            StaffRole.HOUSE_TUTOR,
            StaffRole.MEDICAL,
        )
    ):
        if profile.role == StaffRole.FORM_MASTER:
            return queryset.filter(created_by=user)
        if profile.is_teaching_staff:
            return queryset.filter(
                Q(created_by=user)
                | Q(confirmations__confirmation_type="teacher")
            ).distinct()
        if profile.role in (
            StaffRole.ACADEMIC_HEAD,
            StaffRole.HOD,
            StaffRole.FORM_MASTER,
            StaffRole.COUNSELLOR,
        ):
            return queryset.none()
    if (
        profile
        and profile.has_role(StaffRole.MEDICAL)
        and not user.is_superuser
        and not profile.has_role(*ADMIN_ROLES, StaffRole.SENIOR_HOUSEMASTER, StaffRole.HOUSEMASTER)
    ):
        return queryset.filter(exeat_type=Exeat.ExeatType.MEDICAL)
    if profile and profile.role == StaffRole.GATE_OFFICER and not user.is_superuser:
        return queryset.filter(status=Exeat.Status.APPROVED)
    return filter_queryset_by_house(user, queryset, "student__house_id")


def role_required(*allowed_roles):
    """
    Require one of the allowed institutional roles.

    ActiveWorkspaceMiddleware separately enforces workspace selection for
    workspace-specific routes. Superusers bypass role checks.
    """
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect('core:login')
            if request.user.is_superuser:
                return view_func(request, *args, **kwargs)

            profile = get_user_profile(request.user)
            if profile and profile.has_role(*allowed_roles):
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
    """
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser:
        return True

    profile = profile or get_user_profile(user)
    if not profile:
        return False
    if not profile.has_role(*EXEAT_APPROVAL_ROLES):
        return False
    if (
        not profile.has_role(*ADMIN_ROLES, StaffRole.SENIOR_HOUSEMASTER, StaffRole.MEDICAL)
        and profile.has_role(StaffRole.HOUSEMASTER)
    ):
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

NON_TEACHING_ROLES = (
    StaffRole.UNASSIGNED,
    StaffRole.ADMIN,
    StaffRole.GATE_OFFICER,
    StaffRole.MEDICAL,
    StaffRole.COUNSELLOR,
)

DUAL_HAT_OFFICIAL_ROLES = (
    StaffRole.ACADEMIC_HEAD,
    StaffRole.SENIOR_HOUSEMASTER,
    StaffRole.HOUSEMASTER,
    StaffRole.HOD,
    StaffRole.FORM_MASTER,
    StaffRole.HOUSE_TUTOR,
)

TEACHING_ELIGIBLE_ROLES = (
    StaffRole.TEACHER,
    *DUAL_HAT_OFFICIAL_ROLES,
)

TEACHING_WORKSPACE_ROLES = (
    StaffRole.TEACHER,
)


def is_subject_teacher_user(user) -> bool:
    """
    Return True strictly when `user` is an active classroom/subject teacher
    (either `role == TEACHER` or dual-hat `is_teacher=True` on an eligible official role).
    """
    if (
        not user
        or not getattr(user, "is_authenticated", False)
        or not getattr(user, "is_active", False)
    ):
        return False
    if not feature_enabled("academic_features"):
        return False
    profile = get_user_profile(user)
    return bool(profile and profile.is_teaching_staff)


def get_teaching_eligible_profiles_queryset():
    """Return active staff profiles marked as classroom/subject teachers."""
    return (
        UserProfile.objects.filter(user__is_active=True)
        .exclude(role__in=NON_TEACHING_ROLES)
        .filter(Q(role=StaffRole.TEACHER) | Q(is_teacher=True))
        .select_related("user", "department")
        .order_by("user__first_name", "user__last_name", "user__username")
    )


def get_form_master_eligible_profiles_queryset():
    """Return active staff profiles eligible for Form Master class assignment."""
    return (
        UserProfile.objects.filter(user__is_active=True)
        .exclude(role__in=NON_TEACHING_ROLES)
        .filter(
            Q(role__in=(StaffRole.FORM_MASTER, StaffRole.TEACHER))
            | Q(is_teacher=True)
        )
        .select_related("user", "department")
        .order_by("user__first_name", "user__last_name", "user__username")
    )


def get_hod_eligible_profiles_queryset():
    """Return active staff profiles eligible to head a Department (StaffRole.HOD)."""
    return (
        UserProfile.objects.filter(user__is_active=True, role=StaffRole.HOD)
        .select_related("user", "department")
        .order_by("user__first_name", "user__last_name", "user__username")
    )


def is_academic_head_or_admin(user) -> bool:
    """
    Return True if `user` is a System Administrator or Assistant Headmaster (Academics)
    authorized to oversee school-wide teaching/learning, timetable generation,
    and yearly Form Master assignments.
    """
    if not user or not getattr(user, "is_authenticated", False):
        return False
    if user.is_superuser:
        return True
    profile = get_user_profile(user)
    return bool(profile and profile.can_oversee_teaching_learning)


def can_manage_timetable(user) -> bool:
    """Return True if `user` can configure bell schedules and trigger timetable generation."""
    if not feature_enabled("academic_features"):
        return False
    return is_academic_head_or_admin(user)


def is_hod_user(user) -> bool:
    """
    Return True if `user` is an HOD (or heads at least one Department),
    Assistant Headmaster (Academics), or System Administrator.
    """
    if not user or not getattr(user, "is_authenticated", False):
        return False
    if not feature_enabled("academic_features"):
        return False
    if is_academic_head_or_admin(user):
        return True
    profile = get_user_profile(user)
    return bool(profile and profile.is_hod)


def is_form_master_user(user) -> bool:
    """Return True strictly if `user` holds the Form Master role or manages a class."""
    if not user or not getattr(user, "is_authenticated", False):
        return False
    if not feature_enabled("academic_features"):
        return False
    profile = get_user_profile(user)
    return bool(profile and profile.is_form_master)


def is_form_master_for_class(user, class_group, academic_year=None) -> bool:
    """Return True strictly if `user` is assigned as Form Master of `class_group`."""
    if (
        not user
        or not getattr(user, "is_authenticated", False)
        or class_group is None
    ):
        return False
    profile = get_user_profile(user)
    if not profile or profile.role in NON_TEACHING_ROLES:
        return False
    if class_group.form_master_id == profile.pk:
        return True
    from core.models import FormMasterAssignment

    qs = FormMasterAssignment.objects.filter(
        class_group=class_group,
        teacher=profile,
        is_active=True,
    )
    if academic_year is not None:
        qs = qs.filter(academic_year=academic_year)
    return qs.exists()


def can_submit_classroom_conduct(user) -> bool:
    """
    Return True strictly if `user` is an active teacher or Form Master allowed to use
    teacher student lookup and submit classroom/form conduct reports.

    Standalone non-teacher housemasters, HODs, Academic Heads, Counsellors,
    Medical, and Gate staff cannot submit teacher classroom conduct reports.
    """
    if (
        not user
        or not getattr(user, "is_authenticated", False)
        or not getattr(user, "is_active", False)
        or user.is_superuser
    ):
        return False
    if not feature_enabled("academic_features"):
        return False
    profile = get_user_profile(user)
    if not profile:
        return False
    return bool(profile.is_teaching_staff or profile.is_form_master)


def can_access_teaching_workspace(user) -> bool:
    """
    Return True strictly if `user` is marked as a classroom/subject teacher.
    Non-teacher admins, Academic Heads, HODs, Housemasters, Form Masters, and
    operational roles cannot access Subject Teacher / Teaching & Learning views.
    """
    return is_subject_teacher_user(user)


def get_available_workspaces(user):
    """
    Compute the ordered list of active institutional workspaces ("hats") a single
    authenticated staff account holds, enabling 1-click switching without logging out.
    """
    if not user or not getattr(user, "is_authenticated", False):
        return []
    profile = get_user_profile(user)
    workspaces = []
    seen = set()

    def _add(key: str, label: str, url_name: str):
        if key not in seen:
            seen.add(key)
            workspaces.append({"key": key, "label": label, "url_name": url_name})

    if user.is_superuser or (profile and profile.has_role(StaffRole.ADMIN)):
        _add("admin", "Executive Admin", "core:dashboard")
        if profile and profile.is_teaching_staff and feature_enabled("academic_features"):
            _add("teaching", "Subject Teacher", "core:teaching_hub")
        return workspaces

    if not profile:
        return workspaces

    academic_enabled = feature_enabled("academic_features")
    has_boarding = bool(
        profile.has_role(
            StaffRole.SENIOR_HOUSEMASTER, StaffRole.HOUSEMASTER, StaffRole.HOUSE_TUTOR
        )
        or getattr(user, "housemaster", None)
    )
    has_acad_head = profile.is_academic_head if academic_enabled else False
    has_hod = profile.is_hod if academic_enabled else False
    has_form_master = profile.is_form_master if academic_enabled else False
    has_teaching = profile.is_teaching_staff if academic_enabled else False

    teaching_spec = (
        ("Teacher Workspace", "core:dashboard")
        if (
            profile.role == StaffRole.TEACHER
            and not (has_boarding or has_acad_head or has_hod or has_form_master)
        )
        else ("Subject Teacher", "core:teaching_hub")
    )
    hat_specs = {}
    if has_boarding:
        hat_specs["boarding"] = ("Boarding & House", "core:dashboard")
    if has_acad_head:
        hat_specs["academic_head"] = (
            "Assistant Headmaster (Academics)",
            "core:academic_head_dashboard",
        )
    if profile.role == StaffRole.GATE_OFFICER:
        hat_specs["gate"] = ("Gate Operations", "core:gate_dashboard")
    if profile.role == StaffRole.MEDICAL:
        hat_specs["medical"] = ("Infirmary / Medical", "core:sick_bay_visits")
    if profile.role == StaffRole.COUNSELLOR:
        hat_specs["counsellor"] = ("Guidance & Counselling", "core:dashboard")
    if has_hod:
        hat_specs["hod"] = ("HOD Department", "core:hod_dashboard")
    if has_form_master:
        hat_specs["form_master"] = ("Form Master", "core:form_master_dashboard")
    if has_teaching:
        hat_specs["teaching"] = teaching_spec

    primary_key_map = {
        StaffRole.SENIOR_HOUSEMASTER: "boarding",
        StaffRole.HOUSEMASTER: "boarding",
        StaffRole.HOUSE_TUTOR: "boarding",
        StaffRole.ACADEMIC_HEAD: "academic_head",
        StaffRole.HOD: "hod",
        StaffRole.FORM_MASTER: "form_master",
        StaffRole.TEACHER: "teaching",
        StaffRole.GATE_OFFICER: "gate",
        StaffRole.MEDICAL: "medical",
        StaffRole.COUNSELLOR: "counsellor",
    }
    primary_key = primary_key_map.get(profile.role)
    if primary_key and primary_key in hat_specs:
        label, url_name = hat_specs[primary_key]
        _add(primary_key, label, url_name)

    for key in (
        "boarding",
        "academic_head",
        "hod",
        "form_master",
        "teaching",
        "gate",
        "medical",
        "counsellor",
    ):
        if key in hat_specs:
            label, url_name = hat_specs[key]
            _add(key, label, url_name)

    return workspaces


# Tuples represent shared routes that accept more than one active workspace;
# the existing role checks still authorize each specific action.
_WORKSPACE_URL_ROUTE_MAP = {
    "academic_head_dashboard": "academic_head",
    "timetable_dashboard": "academic_head",
    "timetable_curriculum": "academic_head",
    "timetable_settings": "academic_head",
    "timetable_generate": "academic_head",
    "timetable_notify_teachers": "academic_head",
    "classroom_timetable": ("academic_head", "hod", "form_master", "teaching"),
    "timetable_update_slot": "academic_head",
    "teacher_timetable": ("academic_head", "hod", "form_master", "teaching"),
    "print_classroom_timetable": ("academic_head", "hod", "form_master", "teaching"),
    "print_teacher_timetable": ("academic_head", "hod", "form_master", "teaching"),
    "print_all_timetables": "academic_head",
    "hod_dashboard": "hod",
    "form_master_dashboard": "form_master",
    "form_master_detail": "form_master",
    "teaching_hub": "teaching",
    "teachers_dashboard_alias": "teaching",
    "teacher_preferences": "teaching",
    "lesson_attendance": "teaching",
    "subject_assessment": "teaching",
    "teacher_student_lookup": ("admin", "teaching"),
    "teacher_incident_list": ("admin", "boarding", "teaching", "academic_head"),
    "teacher_incident_create": ("admin", "boarding", "teaching"),
    "teacher_incident_detail": ("admin", "boarding", "teaching", "academic_head"),
    "student_registry": ("admin", "boarding", "academic_head"),
    "student_create": ("admin", "boarding"),
    "student_promotion": ("admin", "boarding"),
    "student_registration_options": ("admin", "boarding", "academic_head"),
    "student_import": ("admin", "boarding"),
    "student_import_template": ("admin", "boarding"),
    "student_record": ("admin", "boarding", "academic_head"),
    "student_id_card": ("admin", "boarding"),
    "student_rotate_public_token": ("admin", "boarding"),
    "student_edit": ("admin", "boarding", "academic_head"),
    "student_photo": ("admin", "boarding", "gate", "teaching", "academic_head"),
    "house_list": ("admin", "boarding"),
    "house_roster": ("admin", "boarding"),
    "house_student_roster": ("admin", "boarding"),
    "house_student_assignment": ("admin", "boarding"),
    "house_bulk_room_assignment": ("admin", "boarding"),
    "house_auto_placement": ("admin", "boarding"),
    "house_room_bed_allocation": ("admin", "boarding"),
    "house_assign_vacant_bed": ("admin", "boarding"),
    "house_bunk_chart": ("admin", "boarding"),
    "exeat_list": ("admin", "boarding", "medical", "teaching", "form_master"),
    "exeat_approvals": ("admin", "boarding", "medical"),
    "exeat_create": ("admin", "boarding", "teaching", "form_master"),
    "exeat_detail": ("admin", "boarding", "medical", "teaching", "form_master"),
    "exeat_review": ("admin", "boarding", "medical"),
    "exeat_bulk_approve": ("admin", "boarding", "medical"),
    "exeat_action": ("admin", "boarding", "medical", "teaching"),
    "exeat_reissue_guardian_link": ("admin", "boarding"),
    "exeat_reconcile": ("admin", "boarding", "teaching"),
    "exeat_reschedule": ("admin", "boarding"),
    "exeat_override": ("admin", "boarding", "medical"),
    "exeat_review_queue": ("admin", "boarding", "medical"),
    "exeat_review_decision": ("admin", "boarding", "medical"),
    "student_search": ("admin", "boarding", "medical", "teaching", "gate"),
    "roll_call_sessions": ("admin", "boarding"),
    "roll_call_create": ("admin", "boarding"),
    "roll_call_print_sheet": ("admin", "boarding"),
    "roll_call_complete": ("admin", "boarding"),
    "roll_call_delete": ("admin", "boarding"),
    "roll_call_notification_read": ("admin", "boarding"),
    "roll_call_mark_all_present": ("admin", "boarding"),
    "roll_call_update_entry": ("admin", "boarding"),
    "roll_call_resolve_absence_follow_up": ("admin", "boarding"),
    "roll_call_corrections": ("admin", "boarding"),
    "roll_call_correction_request": ("admin", "boarding"),
    "roll_call_correction_review": ("admin", "boarding"),
    "roll_call_staff_accounts": ("admin", "boarding"),
    "conduct_list": ("admin", "boarding", "academic_head"),
    "conduct_export": ("admin", "boarding", "academic_head"),
    "incident_create": ("admin", "boarding", "academic_head"),
    "incident_detail": ("admin", "boarding", "academic_head"),
    "dispute_cases": ("admin", "boarding"),
    "dispute_create": ("admin", "boarding"),
    "dispute_roll_call_entries": ("admin", "boarding"),
    "dispute_exeats": ("admin", "boarding"),
    "dispute_detail": ("admin", "boarding"),
    "late_return_incidents": ("admin", "boarding"),
    "late_return_incident_resolve": ("admin", "boarding"),
    "dormitory_capacity_exceptions": ("admin", "boarding"),
    "gate_dashboard": ("admin", "gate"),
    "gate_security": ("admin", "gate"),
    "gate_find_student": ("admin", "gate"),
    "gate_terminal_action": ("admin", "gate"),
    "gate_verify_pass": ("admin", "gate"),
    "gate_print_sheet": ("admin", "gate"),
    "gate_visitors": ("admin", "gate"),
    "gate_visitor_bulk_checkout": ("admin", "gate"),
    "gate_visitor_checkout": ("admin", "gate"),
    "gate_visitors_print": ("admin", "gate"),
    "gate_duty_assignments": ("admin", "gate"),
    "gate_duty_cancel": ("admin", "gate"),
    "sick_bay_visits": ("admin", "medical"),
    "sick_bay_visit_checkout": ("admin", "medical"),
    "reports": ("admin", "boarding"),
    "reports_print": ("admin", "boarding"),
    "report_export": ("admin", "boarding"),
    "scheduled_report_emails": ("admin", "boarding"),
    "boarding_kpi": ("admin", "boarding"),
    "boarding_kpi_export": ("admin", "boarding"),
    "boarding_demographics": ("admin", "boarding"),
    "sms_usage": ("admin", "boarding"),
    "sms_delivery_detail": ("admin", "boarding"),
    "group_sms": ("admin", "boarding"),
    "sms_opt_out": ("admin",),
    "config_audit": ("admin", "boarding"),
    "operational_settings": ("admin",),
    "school_identity_settings": ("admin",),
    "send_staff_password_reset": ("admin",),
    "student_id_export_create": ("admin",),
    "student_id_export_download": ("admin",),
    "whatsapp_inbox": ("admin", "boarding"),
    "whatsapp_reply": ("admin", "boarding"),
    "whatsapp_resolve_conversation": ("admin", "boarding"),
    "configuration": ("admin",),
    "configuration_entity_create": ("admin",),
    "configuration_entity_update": ("admin",),
    "configuration_entity_delete": ("admin",),
    "set_active_term": ("admin",),
    "set_active_year": ("admin",),
    "set_sms_enabled": ("admin",),
    "set_whatsapp_enabled": ("admin",),
    "set_whatsapp_two_way": ("admin",),
}


def get_workspaces_for_route(route_name):
    """Return the workspace keys associated with a named route."""
    route_workspaces = _WORKSPACE_URL_ROUTE_MAP.get(route_name, ())
    if isinstance(route_workspaces, str):
        return (route_workspaces,)
    return route_workspaces


def resolve_active_workspace(request):
    """Resolve the user's current active workspace key from route, session, or primary hat."""
    workspaces = get_available_workspaces(getattr(request, "user", None))
    if not workspaces:
        return None
    valid_keys = {w["key"] for w in workspaces}

    url_name = getattr(getattr(request, "resolver_match", None), "url_name", "") or ""
    session = getattr(request, "session", None)
    session_key = session.get("active_workspace") if session is not None else None
    if session_key == "teacher" and "teaching" in valid_keys:
        return "teaching"
    route_keys = get_workspaces_for_route(url_name)
    if session_key in route_keys and session_key in valid_keys:
        return session_key
    if session_key not in valid_keys and workspaces[0]["key"] in route_keys:
        return workspaces[0]["key"]
    route_key = next((key for key in route_keys if key in valid_keys), None)
    if route_key:
        return route_key
    if session_key in valid_keys:
        return session_key
    return workspaces[0]["key"]


def is_active_workspace(request, workspace_key):
    """Check the selected workspace without inferring one from an unrelated route."""
    session = getattr(request, "session", None)
    session_key = session.get("active_workspace") if session is not None else None
    if session_key == "teacher":
        session_key = "teaching"
    if session_key:
        return session_key == workspace_key
    return resolve_active_workspace(request) == workspace_key


