from datetime import date, time, timedelta
from decimal import Decimal
import random

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.utils import timezone

from core.forms import (
    AssessmentConfigForm,
    BulkClassGroupGeneratorForm,
    TeacherPreferenceForm,
)
from core.models import (
    AcademicTerm,
    AcademicYear,
    Assessment,
    ClassGroup,
    ClassWork,
    Department,
    Examination,
    FormMasterAssignment,
    Guardian,
    House,
    LessonAttendanceRecord,
    ParallelSubjectGroup,
    Period,
    Programme,
    ReservedPeriod,
    Schedule,
    StaffNotification,
    StaffRole,
    Student,
    Subject,
    SubjectAllocation,
    TeacherClassification,
    TeacherPreference,
    TimeSlot,
    TimeTable,
    TimetableGenerationReport,
    TotalAssessment,
    UserProfile,
)
from core.permissions import (
    can_access_teaching_workspace,
    can_manage_timetable,
    is_academic_head_or_admin,
    is_hod_user,
)
from core.services.teaching_learning import (
    assign_or_reassign_form_master,
    carry_over_form_masters_to_year,
    compute_wassce_grade,
    get_academic_head_overview,
    get_form_master_class_overview,
    recalculate_total_assessments,
    record_classwork_marks,
    record_exam_marks,
    record_lesson_attendance,
)
from core.services.timetable import (
    GeneticTimetableGeneratorV2,
    assign_teacher_to_subject_class,
    build_class_group_names_for_programme,
    build_classroom_timetable_matrix,
    build_teacher_timetable_matrix,
    configure_yearly_bell_schedule,
    extract_class_group_form_level,
    generate_programme_class_groups,
    initialize_standard_bell_schedule,
    notify_assigned_teachers_for_year,
    resolve_block_durations,
    submit_teacher_slot_preferences,
    sync_timetable_periods,
    validate_timetable_capacity,
)

User = get_user_model()


class TimetableAndTeachingLearningBackendTests(TestCase):
    def setUp(self):
        self.academic_year = AcademicYear.objects.create(
            name="2026/2027",
            start_date=date(2026, 9, 1),
            end_date=date(2027, 7, 31),
            is_current=True,
        )
        self.term = AcademicTerm.objects.create(
            academic_year=self.academic_year,
            term=AcademicTerm.TermChoice.SEM_1,
            level=AcademicTerm.LevelChoice.ALL,
            start_date=date(2026, 9, 1),
            end_date=date(2026, 12, 18),
            is_current=True,
        )

        # Programmes
        self.prog_agric = Programme.objects.create(name="Agriculture", code="AS")
        self.prog_business = Programme.objects.create(name="Business", code="B")
        self.prog_arts = Programme.objects.create(name="General Arts", code="A")
        self.prog_science = Programme.objects.create(name="General Science", code="Sc")

        # Staff users & profiles
        self.academic_head_user = User.objects.create_user(
            username="acad_head",
            password="password123",
            first_name="Kofi",
            last_name="Mensah",
            is_staff=True,
        )
        self.academic_head_profile, _ = UserProfile.objects.update_or_create(
            user=self.academic_head_user,
            defaults={"role": StaffRole.ACADEMIC_HEAD},
        )

        self.hod_maths_user = User.objects.create_user(
            username="hod_maths",
            password="password123",
            first_name="Ama",
            last_name="Boateng",
            is_staff=True,
        )
        self.hod_maths_profile, _ = UserProfile.objects.update_or_create(
            user=self.hod_maths_user,
            defaults={"role": StaffRole.HOD},
        )

        self.teacher1_user = User.objects.create_user(
            username="tr_patrick",
            password="password123",
            first_name="Patrick",
            last_name="Ayamba",
            is_staff=True,
        )
        self.teacher1_profile, _ = UserProfile.objects.update_or_create(
            user=self.teacher1_user,
            defaults={"role": StaffRole.TEACHER},
        )

        self.teacher2_user = User.objects.create_user(
            username="tr_francis",
            password="password123",
            first_name="Francis",
            last_name="Gyasi",
            is_staff=True,
        )
        self.teacher2_profile, _ = UserProfile.objects.update_or_create(
            user=self.teacher2_user,
            defaults={"role": StaffRole.TEACHER},
        )

        self.teacher3_user = User.objects.create_user(
            username="tr_french",
            password="password123",
            first_name="Adwoa",
            last_name="Osei",
            is_staff=True,
        )
        self.teacher3_profile, _ = UserProfile.objects.update_or_create(
            user=self.teacher3_user,
            defaults={"role": StaffRole.TEACHER},
        )

        # Departments
        self.dept_maths = Department.objects.create(
            name="Mathematics & ICT",
            code="MATH",
            head=self.hod_maths_profile,
        )
        self.dept_langs = Department.objects.create(
            name="Languages & Liberal Arts",
            code="LANG",
        )

        # Subjects
        self.sub_cmaths = Subject.objects.create(
            name="Core Mathematics",
            short_name="C-MATHS",
            code="CMATH",
            category=Subject.Category.CORE,
            department=self.dept_maths,
            default_weekly_slots=4,
        )
        self.sub_ict = Subject.objects.create(
            name="Information & Communications Technology",
            short_name="ICT",
            code="ICT",
            category=Subject.Category.CORE,
            department=self.dept_maths,
            default_weekly_slots=2,
        )
        self.sub_french = Subject.objects.create(
            name="French",
            short_name="FRENCH",
            code="FRE",
            category=Subject.Category.ELECTIVE,
            department=self.dept_langs,
            default_weekly_slots=4,
        )
        self.sub_history = Subject.objects.create(
            name="History",
            short_name="HIST",
            code="HIST",
            category=Subject.Category.ELECTIVE,
            department=self.dept_langs,
            default_weekly_slots=4,
        )

    # ------------------------------------------------------------------
    # 1. Single-Division vs. Multi-Division ClassGroup Naming
    # ------------------------------------------------------------------

    def test_single_vs_multi_division_classgroup_naming_and_level_extraction(self):
        # Single-division programme (Agric -> 2AS, 3AS, no trailing 1)
        single_names = build_class_group_names_for_programme("AS", 2, divisions_count=1)
        self.assertEqual(single_names, ["2AS"])

        agric_classes = generate_programme_class_groups(
            programme=self.prog_agric,
            form_levels=(1, 2, 3),
            divisions_count=1,
        )
        self.assertEqual([c.name for c in agric_classes], ["1AS", "2AS", "3AS"])
        self.assertEqual(agric_classes[1].form_level, 2)
        self.assertEqual(agric_classes[1].level_choice, "SHS2")
        self.assertEqual(extract_class_group_form_level(agric_classes[2]), 3)

        # Multi-division programme (Science -> 3Sc1, 3Sc2)
        sci_classes = generate_programme_class_groups(
            programme=self.prog_science,
            form_levels=(3,),
            divisions_count=2,
        )
        self.assertEqual([c.name for c in sci_classes], ["3Sc1", "3Sc2"])

        form = BulkClassGroupGeneratorForm(
            data={
                "programme": self.prog_business.pk,
                "form_levels": ["2", "3"],
                "divisions_count": 1,
            }
        )
        self.assertTrue(form.is_valid())

    # ------------------------------------------------------------------
    # 2. Academic Head Governance & Yearly Form Master Assignments
    # ------------------------------------------------------------------

    def test_academic_head_form_master_yearly_assignment_and_rollover(self):
        cg_2as = ClassGroup.objects.create(name="2AS", programme=self.prog_agric)
        cg_3b = ClassGroup.objects.create(name="3B", programme=self.prog_business)

        self.assertTrue(is_academic_head_or_admin(self.academic_head_user))
        self.assertTrue(can_manage_timetable(self.academic_head_user))
        self.assertFalse(is_academic_head_or_admin(self.teacher1_user))

        # Regular teacher or HOD cannot assign Form Masters
        with self.assertRaises(PermissionDenied):
            assign_or_reassign_form_master(
                academic_year=self.academic_year,
                class_group=cg_2as,
                teacher=self.teacher1_profile,
                actor=self.hod_maths_user,
            )

        # Academic Head assigns Form Masters for the current year
        assignment = assign_or_reassign_form_master(
            academic_year=self.academic_year,
            class_group=cg_2as,
            teacher=self.teacher1_profile,
            actor=self.academic_head_user,
            notes="Oversee Form 2 Agric",
        )
        cg_2as.refresh_from_db()
        self.assertEqual(cg_2as.form_master, self.teacher1_profile)
        self.assertIsNotNone(assignment.notified_at)
        self.assertTrue(
            StaffNotification.objects.filter(
                user=self.teacher1_user,
                kind=StaffNotification.Kind.FORM_MASTER_ASSIGNMENT,
            ).exists()
        )

        assign_or_reassign_form_master(
            academic_year=self.academic_year,
            class_group=cg_3b,
            teacher=self.teacher2_profile,
            actor=self.academic_head_user,
        )

        # Roll over Form Master assignments into next academic year
        next_year = AcademicYear.objects.create(
            name="2027/2028",
            start_date=date(2027, 9, 1),
            end_date=date(2028, 7, 31),
            is_current=False,
        )
        rollover = carry_over_form_masters_to_year(
            source_year=self.academic_year,
            target_year=next_year,
            actor=self.academic_head_user,
        )
        self.assertEqual(rollover["assigned_count"], 2)
        self.assertEqual(
            FormMasterAssignment.objects.filter(academic_year=next_year).count(),
            2,
        )

    # ------------------------------------------------------------------
    # 3. HOD Pre-Generation Allocation, Notification & Teacher Preferences
    # ------------------------------------------------------------------

    def test_hod_allocation_notification_and_advisory_preference_window(self):
        cg_2as = ClassGroup.objects.create(name="2AS", programme=self.prog_agric)
        timetable = TimeTable.objects.create(
            academic_year=self.academic_year,
            planned_generation_date=timezone.localdate() + timedelta(days=14),
            allocation_lead_days=14,
            preference_window_open=True,
            preference_deadline=timezone.localdate() + timedelta(days=10),
        )
        slots = initialize_standard_bell_schedule(timetable, include_bookends=True)
        self.assertEqual(
            timetable.recommended_allocation_open_date,
            timezone.localdate(),
        )

        self.assertTrue(is_hod_user(self.hod_maths_user))
        self.assertTrue(can_access_teaching_workspace(self.hod_maths_user))

        # HOD of Maths cannot assign Languages subject
        with self.assertRaises(PermissionDenied):
            assign_teacher_to_subject_class(
                academic_year=self.academic_year,
                teacher=self.teacher3_profile,
                subject=self.sub_french,
                class_group=cg_2as,
                assigned_by=self.hod_maths_user,
            )

        # Unassigned teacher cannot submit slot preferences
        with self.assertRaises(ValidationError):
            submit_teacher_slot_preferences(
                academic_year=self.academic_year,
                teacher=self.teacher1_profile,
                preferred_days=["Mon", "Tue"],
            )

        # HOD assigns teacher1 to Core Maths in 2AS (2 weeks before timetable generation)
        tc = assign_teacher_to_subject_class(
            academic_year=self.academic_year,
            teacher=self.teacher1_profile,
            subject=self.sub_cmaths,
            class_group=cg_2as,
            assigned_by=self.hod_maths_user,
            notify=False,
        )
        self.assertIsNone(tc.notified_at)

        # Notify all assigned teachers in the department
        notif_result = notify_assigned_teachers_for_year(
            academic_year=self.academic_year,
            department=self.dept_maths,
            actor=self.hod_maths_user,
        )
        self.assertEqual(notif_result["teachers_notified"], 1)
        tc.refresh_from_db()
        self.assertIsNotNone(tc.notified_at)
        self.assertTrue(
            StaffNotification.objects.filter(
                user=self.teacher1_user,
                kind=StaffNotification.Kind.TEACHING_ASSIGNMENT,
            ).exists()
        )

        # Teacher submits advisory teaching slot preferences while window is open
        morning_slots = [
            s for s in slots if s.type == TimeSlot.SlotType.LESSON and s.label in ("1ST", "2ND")
        ]
        pref = submit_teacher_slot_preferences(
            academic_year=self.academic_year,
            teacher=self.teacher1_profile,
            preferred_days=["Mon", "Wed"],
            preferred_timeslots=morning_slots,
            notes="Prefer morning slots on Monday and Wednesday",
        )
        self.assertEqual(pref.preferred_days, ["Mon", "Wed"])
        self.assertEqual(pref.preferred_timeslots.count(), 2)

        # When the preference window closes, submissions are rejected
        timetable.preference_window_open = False
        timetable.save(update_fields=["preference_window_open"])
        with self.assertRaises(ValidationError):
            submit_teacher_slot_preferences(
                academic_year=self.academic_year,
                teacher=self.teacher1_profile,
                preferred_days=["Thu"],
            )

    # ------------------------------------------------------------------
    # 4. Yearly Dynamic Bell Schedule (3:00 PM vs 4:00 PM) & Randomized Block Splits
    # ------------------------------------------------------------------

    def test_bell_schedule_break_barriers_and_split_strategies(self):
        # 1. Test Last Year's Timetable (7:00 AM to 3:00 PM / 15:00 closing -> 7 periods/day = 35/week)
        last_year = AcademicYear.objects.create(
            name="2025/2026",
            start_date=date(2025, 9, 1),
            end_date=date(2026, 7, 31),
            is_current=False,
        )
        tt_last_year = TimeTable.objects.create(academic_year=last_year)
        slots_3pm = configure_yearly_bell_schedule(
            tt_last_year,
            lessons_start_time=time(7, 0),
            lessons_end_time=time(15, 0),
            period_duration_minutes=60,
            include_bookends=True,
        )
        lesson_slots_3pm = [
            s for s in slots_3pm if s.type == TimeSlot.SlotType.LESSON
        ]
        self.assertEqual(len(lesson_slots_3pm), 7)
        self.assertEqual([s.label for s in lesson_slots_3pm], ["1ST", "2ND", "3RD", "4TH", "5TH", "6TH", "7TH"])
        closing_3pm = [s for s in slots_3pm if s.label == "CLOSING"][0]
        self.assertEqual(closing_3pm.start, time(15, 0))
        self.assertEqual(closing_3pm.end, time(16, 0))

        # 2. Test This Year's Timetable (7:00 AM to 4:00 PM / 16:00 closing -> 8 periods/day = 40/week)
        timetable = TimeTable.objects.create(academic_year=self.academic_year)
        slots = configure_yearly_bell_schedule(
            timetable,
            lessons_start_time=time(7, 0),
            lessons_end_time=time(16, 0),
            period_duration_minutes=60,
            include_bookends=True,
        )
        by_label = {s.label: s for s in slots}
        lesson_slots_4pm = [
            s for s in slots if s.type == TimeSlot.SlotType.LESSON
        ]
        self.assertEqual(len(lesson_slots_4pm), 8)
        self.assertEqual(by_label["CLOSING"].start, time(16, 0))
        self.assertEqual(by_label["CLOSING"].end, time(17, 0))

        # 1ST pairs with 2ND, but 2ND CANNOT pair with 3RD because BREAK FAST sits between them
        self.assertEqual(by_label["1ST"].can_be_double_with, by_label["2ND"])
        self.assertIsNone(by_label["2ND"].can_be_double_with)
        self.assertEqual(by_label["3RD"].can_be_double_with, by_label["4TH"])
        self.assertEqual(by_label["4TH"].can_be_double_with, by_label["5TH"])
        # 5TH CANNOT pair with 6TH because LUNCH sits between them
        self.assertIsNone(by_label["5TH"].can_be_double_with)
        self.assertEqual(by_label["6TH"].can_be_double_with, by_label["7TH"])
        self.assertEqual(by_label["7TH"].can_be_double_with, by_label["8TH"])
        self.assertIsNone(by_label["8TH"].can_be_double_with)
        self.assertIsNone(by_label["CLEANING/MORNING PREP"].can_be_double_with)

        # 3. Verify randomized block splitting rules:
        # 4 = [2, 2] or [2, 1, 1]*, 3 = [2, 1]*, 2 = [2], 1 = [1]
        rng = random.Random(101)
        observed_4 = {
            tuple(resolve_block_durations(4, Subject.SplitStrategy.AUTO, rng=rng))
            for _ in range(40)
        }
        self.assertIn((2, 2), observed_4)
        self.assertTrue(
            observed_4 & {(2, 1, 1), (1, 2, 1), (1, 1, 2)},
            f"Expected randomized [2, 1, 1]* variants in {observed_4}",
        )
        self.assertTrue(
            observed_4.issubset({(2, 2), (2, 1, 1), (1, 2, 1), (1, 1, 2)})
        )

        observed_3 = {
            tuple(resolve_block_durations(3, Subject.SplitStrategy.AUTO, rng=rng))
            for _ in range(30)
        }
        self.assertEqual(observed_3, {(2, 1), (1, 2)})
        self.assertEqual(resolve_block_durations(2, Subject.SplitStrategy.AUTO), [2])
        self.assertEqual(resolve_block_durations(1, Subject.SplitStrategy.AUTO), [1])

    # ------------------------------------------------------------------
    # 5. Upgraded V2 Generator: PDF Constraints + Advisory Preferences
    # ------------------------------------------------------------------

    def test_v2_generator_enforces_pdf_constraints_and_advisory_preferences(self):
        """
        End-to-end test of `GeneticTimetableGeneratorV2` verifying:
        1. 4/3/2/1 credit-hour allocations (no 5-slot weekly schedule):
           - 4 slots -> `[2, 2]` or `[2, 1, 1]*`
           - 3 slots -> `[2, 1]*`
           - 2 slots -> `[2]`
           - 1 slot  -> `[1]`
        2. School-wide ReservedPeriods (`WORSHIP` on Wed 1ST, `PLC/VLC` on Tue 4TH-5TH)
           vs. Form-3-only ReservedPeriod (`RESEARCH` on Wed 2ND for `SHS3` only).
        3. Intra-class Parallel Electives (`FRENCH` / `HIST` in `2AS` via `ParallelSubjectGroup`).
        4. Inter-class Combined / Joint Sessions (`3B` and `3A3` taught `ICT` together by `tr_patrick`).
        5. Advisory Teacher Preferences & Bottleneck Resolution Log.
        """
        timetable = TimeTable.objects.create(
            academic_year=self.academic_year,
            lessons_start_time=time(7, 0),
            lessons_end_time=time(16, 0),
            period_duration_minutes=60,
            include_bookends=True,
        )
        slots = configure_yearly_bell_schedule(timetable, include_bookends=True)
        slot_by_label = {s.label: s for s in slots}

        cg_2as = ClassGroup.objects.create(name="2AS", programme=self.prog_agric)
        cg_3b = ClassGroup.objects.create(name="3B", programme=self.prog_business)
        cg_3a3 = ClassGroup.objects.create(name="3A3", programme=self.prog_arts)

        # Reserved Periods:
        # - WORSHIP: Wednesday 1ST for ALL forms
        # - PLC/VLC: Tuesday 4TH & 5TH for ALL forms
        # - RESEARCH: Wednesday 2ND for SHS3 (Form 3) ONLY
        ReservedPeriod.objects.create(
            timetable=timetable,
            name="WORSHIP",
            short_code="WORSHIP",
            day=Period.Day.WEDNESDAY,
            timeslot=slot_by_label["1ST"],
            applies_to_level=ReservedPeriod.LevelScope.ALL,
        )
        ReservedPeriod.objects.create(
            timetable=timetable,
            name="PLC/VLC",
            short_code="PLC/VLC",
            day=Period.Day.TUESDAY,
            timeslot=slot_by_label["4TH"],
            applies_to_level=ReservedPeriod.LevelScope.ALL,
        )
        ReservedPeriod.objects.create(
            timetable=timetable,
            name="PLC/VLC",
            short_code="PLC/VLC",
            day=Period.Day.TUESDAY,
            timeslot=slot_by_label["5TH"],
            applies_to_level=ReservedPeriod.LevelScope.ALL,
        )
        ReservedPeriod.objects.create(
            timetable=timetable,
            name="RESEARCH",
            short_code="R",
            day=Period.Day.WEDNESDAY,
            timeslot=slot_by_label["2ND"],
            applies_to_level=ReservedPeriod.LevelScope.SHS3,
        )

        # Additional subjects to test 4, 3, 2, 1 slot splits (zero 5-slot subjects)
        sub_eng = Subject.objects.create(
            name="English Language",
            short_name="ENG",
            code="ENG",
            category=Subject.Category.CORE,
            department=self.dept_langs,
            default_weekly_slots=4,
        )
        sub_pe = Subject.objects.create(
            name="Physical Education",
            short_name="PE",
            code="PE",
            category=Subject.Category.CORE,
            department=self.dept_maths,
            default_weekly_slots=3,
        )

        # Allocations (only 4, 3, 2 slots/week — no 5-period subjects)
        for form_code in ("2", "3"):
            SubjectAllocation.objects.create(
                academic_year=self.academic_year,
                subject=self.sub_cmaths,
                form=form_code,
                required_slots=4,
            )
            SubjectAllocation.objects.create(
                academic_year=self.academic_year,
                subject=sub_eng,
                form=form_code,
                required_slots=4,
            )
            SubjectAllocation.objects.create(
                academic_year=self.academic_year,
                subject=sub_pe,
                form=form_code,
                required_slots=3,
            )
            SubjectAllocation.objects.create(
                academic_year=self.academic_year,
                subject=self.sub_ict,
                form=form_code,
                required_slots=2,
            )
        SubjectAllocation.objects.create(
            academic_year=self.academic_year,
            subject=self.sub_french,
            form="2",
            required_slots=4,
        )
        SubjectAllocation.objects.create(
            academic_year=self.academic_year,
            subject=self.sub_history,
            form="2",
            required_slots=4,
        )

        # Intra-class Parallel Subject Group in 2AS: FRENCH and HIST taught at the same time
        pg = ParallelSubjectGroup.objects.create(
            academic_year=self.academic_year,
            class_group=cg_2as,
            name="Elective Pair A",
        )
        pg.subjects.set([self.sub_french, self.sub_history])

        # Teacher Classifications:
        # 1. 2AS: C-MATHS (tr_patrick, 4), ENG (tr_french, 4), PE (tr_francis, 3), FRENCH/HIST parallel (tr_french / tr_francis, 4)
        assign_teacher_to_subject_class(
            self.academic_year, self.teacher1_profile, self.sub_cmaths, cg_2as
        )
        assign_teacher_to_subject_class(
            self.academic_year, self.teacher3_profile, sub_eng, cg_2as
        )
        assign_teacher_to_subject_class(
            self.academic_year, self.teacher2_profile, sub_pe, cg_2as
        )
        assign_teacher_to_subject_class(
            self.academic_year, self.teacher3_profile, self.sub_french, cg_2as
        )
        assign_teacher_to_subject_class(
            self.academic_year, self.teacher2_profile, self.sub_history, cg_2as
        )

        # 2. 3B & 3A3: Joint/Combined ICT class taught together by tr_patrick (`3B/3A3`, 2 slots)
        assign_teacher_to_subject_class(
            self.academic_year,
            self.teacher1_profile,
            self.sub_ict,
            cg_3b,
            joint_group="ICT-3B-3A3",
        )
        assign_teacher_to_subject_class(
            self.academic_year,
            self.teacher1_profile,
            self.sub_ict,
            cg_3a3,
            joint_group="ICT-3B-3A3",
        )
        # 3. 3B: C-MATHS (4 slots) taught by tr_patrick, PE (3 slots) taught by tr_francis
        assign_teacher_to_subject_class(
            self.academic_year, self.teacher1_profile, self.sub_cmaths, cg_3b
        )
        assign_teacher_to_subject_class(
            self.academic_year, self.teacher2_profile, sub_pe, cg_3b
        )

        capacity = validate_timetable_capacity(timetable)
        self.assertTrue(capacity["is_valid"])
        self.assertEqual(capacity["total_weekly_lesson_periods"], 40)
        self.assertEqual(capacity["classes"]["2AS"]["reserved_periods"], 3)
        self.assertEqual(capacity["classes"]["3B"]["reserved_periods"], 4)

        # Advisory Teacher Preferences:
        # - tr_francis prefers Monday, Wednesday, Thursday, Friday (feasible for his 10 slots)
        submit_teacher_slot_preferences(
            academic_year=self.academic_year,
            teacher=self.teacher2_profile,
            preferred_days=["Mon", "Wed", "Thu", "Fri"],
        )
        # - tr_patrick submits an impossible-to-fully-satisfy preference (only Monday 1ST = 1 slot,
        #   whereas tr_patrick teaches 4 + 4 + 2 = 10 slots!). System must override without failing.
        submit_teacher_slot_preferences(
            academic_year=self.academic_year,
            teacher=self.teacher1_profile,
            preferred_days=["Mon"],
            preferred_timeslots=[slot_by_label["1ST"]],
        )

        generator = GeneticTimetableGeneratorV2(
            academic_year=self.academic_year,
            population_size=14,
            generations=25,
            random_seed=42,
        )
        result = generator.generate(triggered_by=self.academic_head_user)

        self.assertTrue(result["success"], f"Unexpected conflicts: {result['conflicts']}")
        self.assertEqual(result["stats"]["remaining_conflicts"], 0)
        self.assertEqual(result["stats"]["high_severity_issues"], 0)

        # Check saved TimetableGenerationReport
        report = TimetableGenerationReport.objects.get(pk=result["report_id"])
        self.assertEqual(report.status, TimetableGenerationReport.Status.SUCCESS)
        self.assertGreater(report.preferences_evaluated, 0)
        self.assertGreater(report.preferences_satisfied, 0)
        self.assertGreater(report.preferences_overridden, 0)

        # tr_francis preferences should be completely satisfied
        francis_pref_report = report.preference_report_json["teachers"][
            str(self.teacher2_profile.pk)
        ]
        self.assertEqual(francis_pref_report["overridden_slots"], 0)
        self.assertEqual(
            francis_pref_report["system_decision"], "COMPLETELY_SATISFIED"
        )

        # tr_patrick's 1-slot preference was partially satisfied / overridden by system decision
        patrick_pref_report = report.preference_report_json["teachers"][
            str(self.teacher1_profile.pk)
        ]
        self.assertGreater(patrick_pref_report["overridden_slots"], 0)

        # Check Level-Scoped Reserved Periods:
        # Wed 2ND is reserved as 'R' (RESEARCH) in 3B and 3A3 (SHS3), but NOT reserved in 2AS (SHS2)
        wed_2nd_period = Period.objects.get(
            timetable=timetable,
            day=Period.Day.WEDNESDAY,
            timeslot=slot_by_label["2ND"],
        )
        self.assertTrue(
            Schedule.objects.filter(
                timetable=timetable,
                class_group=cg_3b,
                period=wed_2nd_period,
                reserved_label="R",
            ).exists()
        )
        self.assertFalse(
            Schedule.objects.filter(
                timetable=timetable,
                class_group=cg_2as,
                period=wed_2nd_period,
                reserved_label="R",
            ).exists()
        )

        # Check Joint Multi-Class Sessions (`3B` and `3A3` for `ICT`):
        ict_3b_periods = set(
            Schedule.objects.filter(
                timetable=timetable,
                class_group=cg_3b,
                subject=self.sub_ict,
            ).values_list("period_id", flat=True)
        )
        ict_3a3_periods = set(
            Schedule.objects.filter(
                timetable=timetable,
                class_group=cg_3a3,
                subject=self.sub_ict,
            ).values_list("period_id", flat=True)
        )
        self.assertEqual(len(ict_3b_periods), 2)
        self.assertEqual(ict_3b_periods, ict_3a3_periods)

        # Check Intra-Class Parallel Electives (`FRENCH` and `HIST` in `2AS`):
        french_2as_periods = set(
            Schedule.objects.filter(
                timetable=timetable,
                class_group=cg_2as,
                subject=self.sub_french,
            ).values_list("period_id", flat=True)
        )
        hist_2as_periods = set(
            Schedule.objects.filter(
                timetable=timetable,
                class_group=cg_2as,
                subject=self.sub_history,
            ).values_list("period_id", flat=True)
        )
        self.assertEqual(len(french_2as_periods), 4)
        self.assertEqual(french_2as_periods, hist_2as_periods)

        # Check 4-credit subject (`C-MATHS` in `3B`) has 4 slots split into either [2, 2] (2 days) or [2, 1, 1]* (3 days)
        cmath_3b_days = list(
            Schedule.objects.filter(
                timetable=timetable,
                class_group=cg_3b,
                subject=self.sub_cmaths,
            ).values_list("period__day", flat=True)
        )
        self.assertEqual(len(cmath_3b_days), 4)
        self.assertIn(len(set(cmath_3b_days)), {2, 3})

        # Check 3-credit subject (`PE` in `3B`) has 3 slots across 2 distinct days ([2, 1]*)
        pe_3b_days = list(
            Schedule.objects.filter(
                timetable=timetable,
                class_group=cg_3b,
                subject=sub_pe,
            ).values_list("period__day", flat=True)
        )
        self.assertEqual(len(pe_3b_days), 3)
        self.assertEqual(len(set(pe_3b_days)), 2)

        # Check Matrix Builders for Class & Teacher Print Grids
        class_matrix = build_classroom_timetable_matrix(timetable, cg_2as)
        self.assertEqual(len(class_matrix["rows"]), 5)
        parallel_cells = [
            cell
            for row in class_matrix["rows"]
            for cell in row["cells"]
            if cell.get("is_parallel")
        ]
        self.assertEqual(sum(c["colspan"] for c in parallel_cells), 4)

        teacher_matrix = build_teacher_timetable_matrix(
            timetable, self.teacher1_profile
        )
        joint_cells = [
            cell
            for row in teacher_matrix["rows"]
            for cell in row["cells"]
            if cell.get("is_joint")
        ]
        self.assertEqual(len(joint_cells), 1)
        self.assertEqual(joint_cells[0]["class_label"], "3A3/3B")
        self.assertEqual(joint_cells[0]["colspan"], 2)

    # ------------------------------------------------------------------
    # 6. Teaching & Learning: Lesson Attendance, SBA + Exam & Overviews
    # ------------------------------------------------------------------

    def test_lesson_attendance_and_continuous_assessment_sba_grading(self):
        cg_2as = ClassGroup.objects.create(name="2AS", programme=self.prog_agric)
        house = House.objects.create(name="Kwame Nkrumah House")
        guardian = Guardian.objects.create(
            full_name="Mr. Mensah",
            phone_number="+233240000001",
        )

        student1 = Student.objects.create(
            admission_no="SHS-2026-001",
            index_number="1020304001",
            full_name="Abena Boateng",
            gender=Student.Gender.FEMALE,
            programme=self.prog_agric,
            class_group=cg_2as,
            house=house,
            residency=Student.ResidencyStatus.DAY,
            guardian=guardian,
        )
        student2 = Student.objects.create(
            admission_no="SHS-2026-002",
            index_number="1020304002",
            full_name="Kwesi Appiah",
            gender=Student.Gender.MALE,
            programme=self.prog_agric,
            class_group=cg_2as,
            house=house,
            residency=Student.ResidencyStatus.DAY,
            guardian=guardian,
        )

        assign_or_reassign_form_master(
            academic_year=self.academic_year,
            class_group=cg_2as,
            teacher=self.teacher1_profile,
            actor=self.academic_head_user,
        )
        assign_teacher_to_subject_class(
            academic_year=self.academic_year,
            teacher=self.teacher1_profile,
            subject=self.sub_cmaths,
            class_group=cg_2as,
            assigned_by=self.hod_maths_user,
        )

        # 1. Record Lesson Attendance
        session = record_lesson_attendance(
            academic_year=self.academic_year,
            academic_term=self.term,
            class_group=cg_2as,
            subject=self.sub_cmaths,
            teacher=self.teacher1_profile,
            status_by_student_id={
                student1.pk: LessonAttendanceRecord.Status.PRESENT,
                student2.pk: LessonAttendanceRecord.Status.ABSENT,
            },
            topic_taught="Quadratic Equations",
        )
        self.assertEqual(session.records.count(), 2)

        # 2. Continuous Assessment (30% SBA / 70% Exam)
        bad_form = AssessmentConfigForm(
            data={
                "classwork_percentage": "40.00",
                "exam_percentage": "70.00",
                "is_locked": False,
            }
        )
        self.assertFalse(bad_form.is_valid())

        assessment = Assessment.objects.create(
            academic_year=self.academic_year,
            academic_term=self.term,
            class_group=cg_2as,
            subject=self.sub_cmaths,
            teacher=self.teacher1_profile,
            classwork_percentage=Decimal("30.00"),
            exam_percentage=Decimal("70.00"),
        )
        cw1 = ClassWork.objects.create(
            assessment=assessment,
            title="Quiz 1",
            max_score=Decimal("20.00"),
        )
        cw2 = ClassWork.objects.create(
            assessment=assessment,
            title="Mid-Term Test",
            max_score=Decimal("20.00"),
        )
        exam = Examination.objects.create(
            assessment=assessment,
            title="End of First Semester Exam",
            max_score=Decimal("100.00"),
        )

        # Student 1: 18/20 + 18/20 = 36/40 SBA (90% of 30 = 27.00) + 80/100 Exam (80% of 70 = 56.00) -> 83.00% (A1, Rank 1)
        # Student 2: 10/20 + 10/20 = 20/40 SBA (50% of 30 = 15.00) + 50/100 Exam (50% of 70 = 35.00) -> 50.00% (C6, Rank 2)
        record_classwork_marks(
            cw1,
            {student1.pk: Decimal("18.00"), student2.pk: Decimal("10.00")},
            recalculate=False,
        )
        record_classwork_marks(
            cw2,
            {student1.pk: Decimal("18.00"), student2.pk: Decimal("10.00")},
            recalculate=False,
        )
        record_exam_marks(
            exam,
            {student1.pk: Decimal("80.00"), student2.pk: Decimal("50.00")},
            recalculate=True,
        )

        tot1 = TotalAssessment.objects.get(assessment=assessment, student=student1)
        tot2 = TotalAssessment.objects.get(assessment=assessment, student=student2)

        self.assertEqual(tot1.scaled_classwork_score, Decimal("27.00"))
        self.assertEqual(tot1.scaled_exam_score, Decimal("56.00"))
        self.assertEqual(tot1.total_score, Decimal("83.00"))
        self.assertEqual(tot1.grade, "A1")
        self.assertEqual(tot1.remarks, "Excellent")
        self.assertEqual(tot1.position, 1)

        self.assertEqual(tot2.scaled_classwork_score, Decimal("15.00"))
        self.assertEqual(tot2.scaled_exam_score, Decimal("35.00"))
        self.assertEqual(tot2.total_score, Decimal("50.00"))
        self.assertEqual(tot2.grade, "C6")
        self.assertEqual(tot2.remarks, "Credit")
        self.assertEqual(tot2.position, 2)

        # 3. Form Master & Academic Head Overviews
        fm_overview = get_form_master_class_overview(
            academic_year=self.academic_year,
            class_group=cg_2as,
            actor=self.teacher1_user,
        )
        self.assertEqual(fm_overview["students_count"], 2)
        self.assertEqual(fm_overview["student_summaries"][0]["average_score"], Decimal("83.00"))
        self.assertEqual(fm_overview["student_summaries"][0]["attendance_rate"], 100.0)
        self.assertEqual(fm_overview["student_summaries"][1]["attendance_rate"], 0.0)

        ah_overview = get_academic_head_overview(self.academic_year)
        self.assertEqual(ah_overview["form_masters_assigned"], 1)
        self.assertEqual(ah_overview["total_teacher_allocations"], 1)
        self.assertEqual(ah_overview["lesson_attendance_sessions"], 1)
        self.assertEqual(ah_overview["assessments_count"], 1)

    # ------------------------------------------------------------------
    # 7. Full-Capacity 36/37-Period Multi-Class Stress Test & Sample Dump
    # ------------------------------------------------------------------

    def test_full_capacity_multi_class_simulation_and_repair(self):
        """
        Stress-test a densely packed 36-lesson-period/week curriculum across
        4 classes (`2AS`, `2A1`, `3B`, `3A3`) with 10 subjects per class
        (8 subjects @ 4 periods + 2 subjects @ 2 periods = 36 periods/week,
        plus 3–4 reserved periods = 39–40 out of 40 total weekly slots!),
        shared teachers across classes, parallel electives, joint classes,
        and competing teacher preferences.
        """
        timetable = TimeTable.objects.create(
            academic_year=self.academic_year,
            lessons_start_time=time(7, 0),
            lessons_end_time=time(16, 0),
            period_duration_minutes=60,
            include_bookends=True,
        )
        slots = configure_yearly_bell_schedule(timetable, include_bookends=True)
        slot_by_label = {s.label: s for s in slots}

        # Classes: 2AS (Single-div Agric), 2A1 (Multi-div Arts), 3B (Single-div Business), 3A3 (Multi-div Arts)
        cg_2as = ClassGroup.objects.create(name="2AS", programme=self.prog_agric)
        cg_2a1 = ClassGroup.objects.create(name="2A1", programme=self.prog_arts)
        cg_3b = ClassGroup.objects.create(name="3B", programme=self.prog_business)
        cg_3a3 = ClassGroup.objects.create(name="3A3", programme=self.prog_arts)

        # Reserved Periods:
        # - WORSHIP: Wed 1ST (ALL)
        # - PLC/VLC: Tue 4TH-5TH (ALL)
        # - RESEARCH: Wed 2ND (SHS3 only -> 3B and 3A3 have 36 net periods; 2AS and 2A1 have 37 net periods!)
        ReservedPeriod.objects.create(
            timetable=timetable,
            name="WORSHIP",
            short_code="WORSHIP",
            day=Period.Day.WEDNESDAY,
            timeslot=slot_by_label["1ST"],
            applies_to_level=ReservedPeriod.LevelScope.ALL,
        )
        ReservedPeriod.objects.create(
            timetable=timetable,
            name="PLC/VLC",
            short_code="PLC/VLC",
            day=Period.Day.TUESDAY,
            timeslot=slot_by_label["4TH"],
            applies_to_level=ReservedPeriod.LevelScope.ALL,
        )
        ReservedPeriod.objects.create(
            timetable=timetable,
            name="PLC/VLC",
            short_code="PLC/VLC",
            day=Period.Day.TUESDAY,
            timeslot=slot_by_label["5TH"],
            applies_to_level=ReservedPeriod.LevelScope.ALL,
        )
        ReservedPeriod.objects.create(
            timetable=timetable,
            name="RESEARCH",
            short_code="R",
            day=Period.Day.WEDNESDAY,
            timeslot=slot_by_label["2ND"],
            applies_to_level=ReservedPeriod.LevelScope.SHS3,
        )

        # Create additional teachers and subjects for a full 10-subject curriculum per class
        extra_teachers = {}
        for code, fname, lname in [
            ("eng", "Samuel", "Owusu"),
            ("sci", "Grace", "Mensah"),
            ("soc", "Daniel", "Koomson"),
            ("pe", "Emmanuel", "Tetteh"),
            ("e1", "comfort", "Asare"),
            ("e2", "Richard", "Antwi"),
            ("e3", "millicent", "Boadu"),
            ("e4", "joseph", "Quaye"),
            ("e5", "patience", "Appiah"),
            ("e6", "isaac", "Ofori"),
        ]:
            u = User.objects.create_user(
                username=f"tr_{code}",
                password="password123",
                first_name=fname.title(),
                last_name=lname.title(),
                is_staff=True,
            )
            p, _ = UserProfile.objects.update_or_create(
                user=u, defaults={"role": StaffRole.TEACHER}
            )
            extra_teachers[code] = p

        sub_eng = Subject.objects.create(
            name="English Language", short_name="ENG", code="ENG", category=Subject.Category.CORE, department=self.dept_langs, default_weekly_slots=4
        )
        sub_sci = Subject.objects.create(
            name="Integrated Science", short_name="INT. SCI", code="ISCI", category=Subject.Category.CORE, department=self.dept_maths, default_weekly_slots=4
        )
        sub_soc = Subject.objects.create(
            name="Social Studies", short_name="SOC", code="SOC", category=Subject.Category.CORE, department=self.dept_langs, default_weekly_slots=4
        )
        sub_pe = Subject.objects.create(
            name="Physical Education", short_name="PE", code="PE", category=Subject.Category.CORE, department=self.dept_maths, default_weekly_slots=2
        )
        sub_emaths = Subject.objects.create(
            name="Elective Mathematics", short_name="E-MATHS", code="EMATH", category=Subject.Category.ELECTIVE, department=self.dept_maths, default_weekly_slots=4
        )
        sub_gen_ag = Subject.objects.create(
            name="General Agriculture", short_name="GEN. AG", code="GAG", category=Subject.Category.ELECTIVE, department=self.dept_maths, default_weekly_slots=4
        )
        sub_animal = Subject.objects.create(
            name="Animal Husbandry", short_name="ANIMAL H.", code="ANIM", category=Subject.Category.ELECTIVE, department=self.dept_maths, default_weekly_slots=4
        )
        sub_chem = Subject.objects.create(
            name="Chemistry", short_name="CHEM", code="CHEM", category=Subject.Category.ELECTIVE, department=self.dept_maths, default_weekly_slots=4
        )
        sub_econ = Subject.objects.create(
            name="Economics", short_name="ECONS", code="ECON", category=Subject.Category.ELECTIVE, department=self.dept_langs, default_weekly_slots=4
        )
        sub_gov = Subject.objects.create(
            name="Government", short_name="GOVT", code="GOV", category=Subject.Category.ELECTIVE, department=self.dept_langs, default_weekly_slots=4
        )
        sub_crs = Subject.objects.create(
            name="Christian Religious Studies", short_name="CRS", code="CRS", category=Subject.Category.ELECTIVE, department=self.dept_langs, default_weekly_slots=3
        )
        sub_bman = Subject.objects.create(
            name="Business Management", short_name="B. MGT", code="BMGT", category=Subject.Category.ELECTIVE, department=self.dept_langs, default_weekly_slots=4
        )
        sub_acc = Subject.objects.create(
            name="Financial Accounting", short_name="F. ACC", code="FACC", category=Subject.Category.ELECTIVE, department=self.dept_langs, default_weekly_slots=4
        )

        # Assign full 36-period curriculum to 2AS (4*8 + 2 + 2 = 36 periods)
        for sub, tr in [
            (self.sub_cmaths, self.teacher1_profile),
            (sub_eng, extra_teachers["eng"]),
            (sub_sci, extra_teachers["sci"]),
            (sub_soc, extra_teachers["soc"]),
            (sub_pe, extra_teachers["pe"]),
            (self.sub_ict, self.teacher2_profile),
            (sub_emaths, extra_teachers["e1"]),
            (sub_gen_ag, extra_teachers["e2"]),
            (sub_animal, extra_teachers["e3"]),
            (sub_chem, extra_teachers["e4"]),
        ]:
            assign_teacher_to_subject_class(self.academic_year, tr, sub, cg_2as)

        # Assign full 35-period curriculum to 2A1 with Parallel Electives (FRENCH / HIST = 4 slots) + CRS (3 slots)
        pg_2a1 = ParallelSubjectGroup.objects.create(
            academic_year=self.academic_year,
            class_group=cg_2a1,
            name="French / History Option",
        )
        pg_2a1.subjects.set([self.sub_french, self.sub_history])
        for sub, tr in [
            (self.sub_cmaths, extra_teachers["e1"]),
            (sub_eng, extra_teachers["eng"]),
            (sub_sci, extra_teachers["sci"]),
            (sub_soc, extra_teachers["soc"]),
            (sub_pe, extra_teachers["pe"]),
            (self.sub_ict, self.teacher2_profile),
            (sub_econ, extra_teachers["e5"]),
            (sub_gov, extra_teachers["e6"]),
            (sub_crs, self.teacher3_profile),
            (self.sub_french, self.teacher3_profile),
            (self.sub_history, self.teacher2_profile),
        ]:
            assign_teacher_to_subject_class(self.academic_year, tr, sub, cg_2a1)

        # Assign full 36-period curriculum to 3B and 3A3 with Joint ICT (`3B/3A3` taught together by tr_patrick)
        assign_teacher_to_subject_class(
            self.academic_year, self.teacher1_profile, self.sub_ict, cg_3b, joint_group="ICT-3B-3A3"
        )
        assign_teacher_to_subject_class(
            self.academic_year, self.teacher1_profile, self.sub_ict, cg_3a3, joint_group="ICT-3B-3A3"
        )
        for sub, tr in [
            (self.sub_cmaths, self.teacher1_profile),
            (sub_eng, extra_teachers["eng"]),
            (sub_sci, extra_teachers["sci"]),
            (sub_soc, extra_teachers["soc"]),
            (sub_pe, extra_teachers["pe"]),
            (sub_bman, extra_teachers["e2"]),
            (sub_acc, extra_teachers["e3"]),
            (sub_econ, extra_teachers["e5"]),
            (sub_emaths, extra_teachers["e1"]),
        ]:
            assign_teacher_to_subject_class(self.academic_year, tr, sub, cg_3b)

        for sub, tr in [
            (self.sub_cmaths, extra_teachers["e4"]),
            (sub_eng, self.teacher3_profile),
            (sub_sci, extra_teachers["e2"]),
            (sub_soc, extra_teachers["e6"]),
            (sub_pe, extra_teachers["pe"]),
            (sub_econ, extra_teachers["e5"]),
            (sub_gov, extra_teachers["e6"]),
            (sub_crs, self.teacher3_profile),
            (self.sub_history, self.teacher2_profile),
        ]:
            assign_teacher_to_subject_class(self.academic_year, tr, sub, cg_3a3)

        # Competing Advisory Teacher Preferences:
        submit_teacher_slot_preferences(
            self.academic_year,
            self.teacher1_profile,
            preferred_days=["Mon", "Tue", "Thu"],
            preferred_timeslots=[slot_by_label["1ST"], slot_by_label["2ND"], slot_by_label["3RD"], slot_by_label["4TH"]],
        )
        submit_teacher_slot_preferences(
            self.academic_year,
            self.teacher2_profile,
            preferred_days=["Mon", "Wed", "Fri"],
        )
        submit_teacher_slot_preferences(
            self.academic_year,
            extra_teachers["eng"],
            preferred_days=["Mon", "Tue"],  # Only 2 days preferred, but teaches 12 slots across 3 classes -> must override some!
        )

        generator = GeneticTimetableGeneratorV2(
            academic_year=self.academic_year,
            population_size=16,
            generations=30,
            random_seed=77,
        )
        result = generator.generate(triggered_by=self.academic_head_user)

        self.assertTrue(result["success"], f"Unexpected conflicts: {result['conflicts']}")
        self.assertEqual(result["stats"]["remaining_conflicts"], 0)
        self.assertEqual(result["stats"]["high_severity_issues"], 0)

