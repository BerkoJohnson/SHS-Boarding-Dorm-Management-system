"""
Teaching & Learning Services: Academic Head Oversight, Yearly Form Master
Assignments, Classroom Lesson Attendance, and Continuous Assessment (SBA + Exams).

Note: Lesson Notes / Lesson Plans are intentionally excluded per product scope.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from core.models import (
    AcademicTerm,
    AcademicYear,
    Assessment,
    ClassGroup,
    ClassWork,
    ClassWorkMark,
    Department,
    Examination,
    ExamMark,
    FormMasterAssignment,
    LessonAttendance,
    LessonAttendanceRecord,
    Period,
    Schedule,
    StaffNotification,
    StaffRole,
    Student,
    Subject,
    TeacherClassification,
    TeacherPreference,
    TimeTable,
    TotalAssessment,
    UserProfile,
    get_user_profile,
)

TWOPLACES = Decimal("0.01")


# ==============================================================================
# 1. ACADEMIC HEAD GOVERNANCE & YEARLY FORM MASTER ASSIGNMENT
# ==============================================================================


def _require_academic_head_or_admin(actor: Any) -> Optional[UserProfile]:
    """Ensure `actor` is an authenticated Academic Head or System Administrator."""
    if actor is None:
        return None
    if not getattr(actor, "is_authenticated", False):
        raise PermissionDenied("Authentication is required.")
    profile = get_user_profile(actor)
    if actor.is_superuser or (profile and profile.can_oversee_teaching_learning):
        return profile
    raise PermissionDenied(
        "Only the Academic Head or System Administrator may manage yearly Form Master assignments and school-wide teaching oversight."
    )


@transaction.atomic
def assign_or_reassign_form_master(
    academic_year: AcademicYear,
    class_group: ClassGroup,
    teacher: UserProfile,
    actor: Any = None,
    notes: str = "",
    notify: bool = True,
) -> FormMasterAssignment:
    """
    Assign or re-assign a Form Master to oversee a `ClassGroup` for an `AcademicYear`.

    Governed by the Academic Head (or System Administrator). Automatically updates
    `ClassGroup.form_master` and sends a `StaffNotification` to the assigned teacher.
    """
    _require_academic_head_or_admin(actor)

    now = timezone.now()
    assignment, _ = FormMasterAssignment.objects.update_or_create(
        academic_year=academic_year,
        class_group=class_group,
        defaults={
            "teacher": teacher,
            "assigned_by": (
                actor if actor and getattr(actor, "is_authenticated", False) else None
            ),
            "is_active": True,
            "notes": (notes or "").strip(),
            "notified_at": now if notify else None,
        },
    )

    if notify and teacher.user_id:
        StaffNotification.objects.create(
            user=teacher.user,
            kind=StaffNotification.Kind.FORM_MASTER_ASSIGNMENT,
            title=f"Form Master Assignment: {class_group.name} ({academic_year.name})",
            message=(
                f"You have been assigned as Form Master for {class_group.name} "
                f"for the {academic_year.name} academic year to oversee the affairs of the class."
            ),
            url="/teachers/dashboard/",
        )

    return assignment


@transaction.atomic
def carry_over_form_masters_to_year(
    source_year: AcademicYear,
    target_year: AcademicYear,
    actor: Any = None,
    overwrite_existing: bool = False,
    notify: bool = True,
) -> Dict[str, Any]:
    """
    Bulk re-assign Form Masters from `source_year` into `target_year` so the
    Academic Head can roll over or adjust yearly Form Master assignments easily.
    """
    _require_academic_head_or_admin(actor)

    source_assignments = list(
        FormMasterAssignment.objects.filter(
            academic_year=source_year,
            is_active=True,
        ).select_related("class_group", "teacher__user")
    )

    created_or_updated: List[FormMasterAssignment] = []
    skipped_classes: List[str] = []

    for src in source_assignments:
        exists = FormMasterAssignment.objects.filter(
            academic_year=target_year,
            class_group=src.class_group,
        ).exists()
        if exists and not overwrite_existing:
            skipped_classes.append(src.class_group.name)
            continue

        assigned = assign_or_reassign_form_master(
            academic_year=target_year,
            class_group=src.class_group,
            teacher=src.teacher,
            actor=actor,
            notes=src.notes,
            notify=notify,
        )
        created_or_updated.append(assigned)

    return {
        "assigned_count": len(created_or_updated),
        "skipped_classes": skipped_classes,
        "assignments": created_or_updated,
    }


def get_academic_head_overview(academic_year: AcademicYear) -> Dict[str, Any]:
    """
    Return a comprehensive Teaching & Learning oversight summary for the Academic Head:
    - Department teacher allocation counts & teacher notification status
    - Pre-generation preference window status & teacher preference submission count
    - Form Master yearly assignment coverage across ClassGroups
    - Lesson attendance session count & Continuous Assessment coverage
    """
    timetable = TimeTable.objects.filter(academic_year=academic_year).first()
    total_classes = ClassGroup.objects.count()
    form_master_count = FormMasterAssignment.objects.filter(
        academic_year=academic_year,
        is_active=True,
    ).count()

    classifications_qs = TeacherClassification.objects.filter(
        academic_year=academic_year
    )
    total_allocations = classifications_qs.count()
    notified_allocations = classifications_qs.filter(
        notified_at__isnull=False
    ).count()
    assigned_teacher_ids = set(
        classifications_qs.values_list("teacher_id", flat=True).distinct()
    )
    preferences_submitted = TeacherPreference.objects.filter(
        academic_year=academic_year,
        teacher_id__in=assigned_teacher_ids,
    ).count()

    departments_summary: List[Dict[str, Any]] = []
    for dept in Department.objects.select_related("head__user").order_by("name"):
        dept_allocs = classifications_qs.filter(subject__department=dept)
        departments_summary.append(
            {
                "department": dept,
                "head": dept.head,
                "subjects_count": dept.subjects.count(),
                "allocations_count": dept_allocs.count(),
                "notified_count": dept_allocs.filter(notified_at__isnull=False).count(),
            }
        )

    return {
        "academic_year": academic_year,
        "timetable": timetable,
        "preference_window_open": (
            timetable.is_preference_submission_open() if timetable else False
        ),
        "total_classes": total_classes,
        "form_masters_assigned": form_master_count,
        "unassigned_form_master_classes": max(0, total_classes - form_master_count),
        "total_teacher_allocations": total_allocations,
        "notified_teacher_allocations": notified_allocations,
        "assigned_teachers_count": len(assigned_teacher_ids),
        "preferences_submitted_count": preferences_submitted,
        "lesson_attendance_sessions": LessonAttendance.objects.filter(
            academic_year=academic_year
        ).count(),
        "assessments_count": Assessment.objects.filter(
            academic_year=academic_year
        ).count(),
        "departments": departments_summary,
    }


# ==============================================================================
# 2. FORM MASTER CLASS AFFAIRS OVERSIGHT
# ==============================================================================


def get_form_master_class_overview(
    academic_year: AcademicYear,
    class_group: ClassGroup,
    actor: Any = None,
) -> Dict[str, Any]:
    """
    Build the Form Master's oversight summary for `class_group` in `academic_year`:
    - Enrolled student roster
    - Assigned subject teachers (`TeacherClassification`)
    - Lesson attendance breakdown per student (`Present`, `Absent`, `Late`, `Excused`)
    - Continuous Assessment (SBA + Exam) subject completion and student averages
    """
    if actor is not None and getattr(actor, "is_authenticated", False):
        profile = get_user_profile(actor)
        is_assigned_fm = FormMasterAssignment.objects.filter(
            academic_year=academic_year,
            class_group=class_group,
            teacher=profile,
            is_active=True,
        ).exists() or (profile and class_group.form_master_id == profile.pk)

        if not (
            actor.is_superuser
            or is_assigned_fm
            or (profile and profile.can_oversee_teaching_learning)
        ):
            raise PermissionDenied(
                "Only the assigned Form Master, Academic Head, or System Administrator may view this class affairs dashboard."
            )

    students = list(
        Student.objects.filter(
            class_group=class_group,
            status=Student.EnrollmentStatus.ENROLLED,
        ).order_by("full_name")
    )
    classifications = list(
        TeacherClassification.objects.filter(
            academic_year=academic_year,
            class_group=class_group,
        )
        .select_related("subject", "teacher__user")
        .order_by("subject__name")
    )

    records = list(
        LessonAttendanceRecord.objects.filter(
            attendance__academic_year=academic_year,
            attendance__class_group=class_group,
        ).select_related("student")
    )
    att_by_student: Dict[Any, Dict[str, int]] = defaultdict(
        lambda: {"Present": 0, "Absent": 0, "Late": 0, "Excused": 0, "total": 0}
    )
    for rec in records:
        bucket = att_by_student[rec.student_id]
        bucket[rec.status] = bucket.get(rec.status, 0) + 1
        bucket["total"] += 1

    totals = list(
        TotalAssessment.objects.filter(
            assessment__academic_year=academic_year,
            assessment__class_group=class_group,
        ).select_related("assessment__subject", "student")
    )
    scores_by_student: Dict[Any, List[Decimal]] = defaultdict(list)
    for tot in totals:
        scores_by_student[tot.student_id].append(tot.total_score)

    student_summaries: List[Dict[str, Any]] = []
    for st in students:
        att = att_by_student[st.pk]
        attended = att["Present"] + att["Late"]
        att_rate = (
            round((attended / att["total"]) * 100.0, 1) if att["total"] > 0 else 100.0
        )
        st_scores = scores_by_student.get(st.pk, [])
        avg_score = (
            (sum(st_scores, Decimal("0.00")) / Decimal(len(st_scores))).quantize(
                TWOPLACES, rounding=ROUND_HALF_UP
            )
            if st_scores
            else Decimal("0.00")
        )
        student_summaries.append(
            {
                "student": st,
                "attendance_counts": dict(att),
                "attendance_rate": att_rate,
                "subjects_assessed": len(st_scores),
                "average_score": avg_score,
            }
        )

    return {
        "academic_year": academic_year,
        "class_group": class_group,
        "form_master": class_group.form_master,
        "students_count": len(students),
        "subject_allocations": classifications,
        "student_summaries": student_summaries,
    }


# ==============================================================================
# 3. LESSON ATTENDANCE SERVICE
# ==============================================================================


@transaction.atomic
def record_lesson_attendance(
    academic_year: AcademicYear,
    class_group: ClassGroup,
    subject: Subject,
    teacher: UserProfile,
    status_by_student_id: Optional[Mapping[Any, str]] = None,
    remarks_by_student_id: Optional[Mapping[Any, str]] = None,
    attendance_date: Optional[date] = None,
    period: Optional[Period] = None,
    schedule: Optional[Schedule] = None,
    academic_term: Optional[AcademicTerm] = None,
    topic_taught: str = "",
    remarks: str = "",
) -> LessonAttendance:
    """
    Create or update a `LessonAttendance` session and record each enrolled student's
    attendance status (`Present`, `Absent`, `Late`, `Excused`).

    Any enrolled student in `class_group` not explicitly listed in `status_by_student_id`
    defaults to `Present`.
    """
    att_date = attendance_date or timezone.localdate()
    valid_statuses = {choice[0] for choice in LessonAttendanceRecord.Status.choices}
    status_map = {str(k): v for k, v in (status_by_student_id or {}).items()}
    remarks_map = {str(k): v for k, v in (remarks_by_student_id or {}).items()}

    for st_val in status_map.values():
        if st_val not in valid_statuses:
            raise ValidationError(
                f"Invalid lesson attendance status '{st_val}'. Valid choices: {', '.join(sorted(valid_statuses))}."
            )

    attendance, _ = LessonAttendance.objects.update_or_create(
        academic_year=academic_year,
        class_group=class_group,
        subject=subject,
        teacher=teacher,
        date=att_date,
        period=period,
        defaults={
            "academic_term": academic_term,
            "schedule": schedule,
            "topic_taught": (topic_taught or "").strip(),
            "remarks": (remarks or "").strip(),
        },
    )

    enrolled_students = list(
        Student.objects.filter(
            class_group=class_group,
            status=Student.EnrollmentStatus.ENROLLED,
        ).order_by("full_name")
    )

    for student in enrolled_students:
        st_key = str(student.pk)
        chosen_status = status_map.get(
            st_key,
            status_map.get(
                str(student.id), LessonAttendanceRecord.Status.PRESENT
            ),
        )
        chosen_remark = remarks_map.get(st_key, "")
        LessonAttendanceRecord.objects.update_or_create(
            attendance=attendance,
            student=student,
            defaults={
                "status": chosen_status,
                "remarks": (chosen_remark or "").strip(),
            },
        )

    return attendance


# ==============================================================================
# 4. CONTINUOUS ASSESSMENT (SBA) & EXAMINATION GRADING SERVICE
# ==============================================================================


def compute_wassce_grade(total_score: Decimal) -> Tuple[str, str]:
    """
    Map a 0–100 percentage score to standard WASSCE / GES SHS grade and remark.
    """
    score = Decimal(str(total_score)).quantize(TWOPLACES, rounding=ROUND_HALF_UP)
    if score >= Decimal("80.00"):
        return "A1", "Excellent"
    if score >= Decimal("70.00"):
        return "B2", "Very Good"
    if score >= Decimal("65.00"):
        return "B3", "Good"
    if score >= Decimal("60.00"):
        return "C4", "Credit"
    if score >= Decimal("55.00"):
        return "C5", "Credit"
    if score >= Decimal("50.00"):
        return "C6", "Credit"
    if score >= Decimal("45.00"):
        return "D7", "Pass"
    if score >= Decimal("40.00"):
        return "E8", "Pass"
    return "F9", "Fail"


@transaction.atomic
def record_classwork_marks(
    classwork: ClassWork,
    scores_by_student_id: Mapping[Any, Any],
    recalculate: bool = True,
) -> List[ClassWorkMark]:
    """
    Upsert per-student marks for a `ClassWork` exercise and optionally recalculate
    the parent `Assessment`'s `TotalAssessment` standings.
    """
    if classwork.assessment.is_locked:
        raise ValidationError("This assessment is locked and cannot be modified.")

    saved_marks: List[ClassWorkMark] = []
    students_by_id = {
        str(s.pk): s
        for s in Student.objects.filter(
            class_group=classwork.assessment.class_group
        )
    }

    for raw_sid, raw_score in scores_by_student_id.items():
        student = students_by_id.get(str(raw_sid))
        if not student:
            continue
        score_dec = Decimal(str(raw_score)).quantize(TWOPLACES, rounding=ROUND_HALF_UP)
        mark, created = ClassWorkMark.objects.get_or_create(
            classwork=classwork,
            student=student,
            defaults={"score": score_dec},
        )
        if not created:
            mark.score = score_dec
            mark.save()
        saved_marks.append(mark)

    if recalculate:
        recalculate_total_assessments(classwork.assessment)

    return saved_marks


@transaction.atomic
def record_exam_marks(
    examination: Examination,
    scores_by_student_id: Mapping[Any, Any],
    recalculate: bool = True,
) -> List[ExamMark]:
    """
    Upsert per-student marks for a terminal `Examination` and optionally recalculate
    the parent `Assessment`'s `TotalAssessment` standings.
    """
    if examination.assessment.is_locked:
        raise ValidationError("This assessment is locked and cannot be modified.")

    saved_marks: List[ExamMark] = []
    students_by_id = {
        str(s.pk): s
        for s in Student.objects.filter(
            class_group=examination.assessment.class_group
        )
    }

    for raw_sid, raw_score in scores_by_student_id.items():
        student = students_by_id.get(str(raw_sid))
        if not student:
            continue
        score_dec = Decimal(str(raw_score)).quantize(TWOPLACES, rounding=ROUND_HALF_UP)
        mark, created = ExamMark.objects.get_or_create(
            examination=examination,
            student=student,
            defaults={"score": score_dec},
        )
        if not created:
            mark.score = score_dec
            mark.save()
        saved_marks.append(mark)

    if recalculate:
        recalculate_total_assessments(examination.assessment)

    return saved_marks


@transaction.atomic
def recalculate_total_assessments(
    assessment: Assessment,
) -> List[TotalAssessment]:
    """
    Recompute `TotalAssessment` rows for all enrolled students in `assessment.class_group`:
    - Sums raw `ClassWorkMark` scores across all `ClassWork` exercises under `assessment`
      and scales them to `assessment.classwork_percentage` (e.g. 30%).
    - Scales `ExamMark` under `assessment.examination` to `assessment.exam_percentage`
      (e.g. 70%).
    - Computes `total_score = scaled_classwork_score + scaled_exam_score`, WASSCE
      `grade` (`A1`–`F9`), `remarks`, and tie-aware class `position`.
    """
    students = list(
        Student.objects.filter(
            class_group=assessment.class_group,
            status=Student.EnrollmentStatus.ENROLLED,
        ).order_by("full_name")
    )

    classworks = list(assessment.classworks.all())
    total_cw_max = sum(
        (cw.max_score for cw in classworks), Decimal("0.00")
    )

    cw_marks_by_student: Dict[Any, Decimal] = defaultdict(lambda: Decimal("0.00"))
    for mark in ClassWorkMark.objects.filter(classwork__in=classworks):
        cw_marks_by_student[mark.student_id] += mark.score

    exam = getattr(assessment, "examination", None)
    exam_max = exam.max_score if exam else Decimal("100.00")
    exam_marks_by_student: Dict[Any, Decimal] = {}
    if exam:
        for em in ExamMark.objects.filter(examination=exam):
            exam_marks_by_student[em.student_id] = em.score

    cw_weight = assessment.classwork_percentage or Decimal("30.00")
    exam_weight = assessment.exam_percentage or Decimal("70.00")

    upserted: List[TotalAssessment] = []
    for student in students:
        raw_cw = cw_marks_by_student.get(student.pk, Decimal("0.00"))
        if total_cw_max > Decimal("0.00"):
            scaled_cw = ((raw_cw / total_cw_max) * cw_weight).quantize(
                TWOPLACES, rounding=ROUND_HALF_UP
            )
        else:
            scaled_cw = Decimal("0.00")

        raw_exam = exam_marks_by_student.get(student.pk, Decimal("0.00"))
        if exam and exam_max > Decimal("0.00"):
            scaled_exam = ((raw_exam / exam_max) * exam_weight).quantize(
                TWOPLACES, rounding=ROUND_HALF_UP
            )
        else:
            scaled_exam = Decimal("0.00")

        total_score = (scaled_cw + scaled_exam).quantize(
            TWOPLACES, rounding=ROUND_HALF_UP
        )
        grade, remark = compute_wassce_grade(total_score)

        tot, _ = TotalAssessment.objects.update_or_create(
            assessment=assessment,
            student=student,
            defaults={
                "raw_classwork_score": raw_cw,
                "raw_classwork_max": total_cw_max,
                "scaled_classwork_score": scaled_cw,
                "raw_exam_score": raw_exam,
                "scaled_exam_score": scaled_exam,
                "total_score": total_score,
                "grade": grade,
                "remarks": remark,
            },
        )
        upserted.append(tot)

    # Compute tie-aware competition positions (1, 1, 3, ...)
    upserted.sort(key=lambda t: (-t.total_score, t.student.full_name))
    current_rank = 0
    last_score: Optional[Decimal] = None
    for idx, tot in enumerate(upserted, start=1):
        if last_score is None or tot.total_score < last_score:
            current_rank = idx
            last_score = tot.total_score
        if tot.position != current_rank:
            tot.position = current_rank
            tot.save(update_fields=["position", "updated_at"])

    return upserted
