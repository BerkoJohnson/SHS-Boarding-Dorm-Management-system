"""Teacher lookup contracts: useful school information without management access."""
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.models import (
    AcademicTerm, DisciplinaryCode, Dormitory, Exeat, ExeatMovement, ExeatReconciliation,
    Guardian, House, HouseMaster, Programme, StaffRole, Student, UserProfile,
)
from core.testing import create_active_calendar


class TeacherLookupTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.year, cls.term = create_active_calendar(start_date=timezone.localdate() - timezone.timedelta(days=30))
        cls.teacher = get_user_model().objects.create_user("lookup-teacher", password="test-password")
        UserProfile.objects.update_or_create(user=cls.teacher, defaults={"role": StaffRole.TEACHER})
        cls.house = House.objects.create(name="Lookup House")
        cls.other_house = House.objects.create(name="Other Lookup House")
        dormitory = Dormitory.objects.create(
            house=cls.house, name="Lookup Dormitory", gender=Dormitory.GenderBlock.MALE, capacity=20,
        )
        programme = Programme.objects.create(name="Lookup Science", code="LKSCI")
        cls.student = Student.objects.create(
            full_name="Lookup Student", admission_no="LK-001", index_number="LK-IDX-001",
            gender=Student.Gender.MALE, programme=programme, house=cls.house, dormitory=dormitory,
            residency=Student.ResidencyStatus.BOARDING,
        )
        cls.day_student = Student.objects.create(
            full_name="Lookup Day Student", admission_no="LK-DAY", index_number="LK-DAY-IDX", gender=Student.Gender.MALE,
            programme=programme, house=cls.other_house, residency=Student.ResidencyStatus.DAY,
        )
        cls.completed = Student.objects.create(
            full_name="Lookup Completed Student", admission_no="LK-OLD", index_number="LK-OLD-IDX", gender=Student.Gender.MALE,
            programme=programme, residency=Student.ResidencyStatus.DAY,
        )
        # This test exercises lookup eligibility, not the separately tested phase-out workflow.
        Student.objects.filter(pk=cls.completed.pk).update(status=Student.EnrollmentStatus.COMPLETED)
        hm_user = get_user_model().objects.create_user("lookup-housemaster")
        UserProfile.objects.update_or_create(user=hm_user, defaults={"role": StaffRole.HOUSEMASTER})
        cls.housemaster = HouseMaster.objects.create(user=hm_user, full_name="Lookup Housemaster", staff_id="LK-HM",
                                                     phone_number="+233201234567", house=cls.house)
        cls.guardian = Guardian.objects.create(full_name="Lookup Guardian", phone_number="+233241112233")
        cls.student.guardian = cls.guardian
        cls.student.save(update_fields=["guardian"])

    def setUp(self):
        self.client.force_login(self.teacher)
        self.feature_patch = patch("core.teacher_views.feature_enabled", return_value=True)
        self.feature_patch.start()
        self.addCleanup(self.feature_patch.stop)

    def lookup(self, q="LK-001", at=None, **kwargs):
        data = {"q": q}
        if at:
            data["at"] = at
        response = self.client.get("/teacher/students/", data, **kwargs)
        self.assertEqual(response.status_code, 200)
        return response

    def pass_for(self, *, departure=None, expected_return=None, status=Exeat.Status.APPROVED):
        now = timezone.now()
        return Exeat.objects.create(
            student=self.student, exeat_type=Exeat.ExeatType.MEDICAL,
            expected_departure=departure or now - timezone.timedelta(hours=1),
            expected_return=expected_return or now + timezone.timedelta(hours=2),
            status=status, destination="PRIVATE_DESTINATION", reason="PRIVATE_DIAGNOSIS",
            approved_by=self.housemaster if status == Exeat.Status.APPROVED else None,
        )

    def test_lookup_includes_active_boarders_and_day_students_across_houses(self):
        response = self.lookup("Lookup")
        self.assertContains(response, "Lookup Student")
        self.assertContains(response, "Lookup Day Student")
        self.assertNotContains(response, "Lookup Completed Student")
        self.assertContains(response, 'hx-sync="this:replace"')
        self.assertContains(response, "Lookup Housemaster")
        self.assertContains(response, "+233201234567")
        self.assertNotContains(response, 'href="/students/"')
        self.assertIn("no-store", response["Cache-Control"])

    def test_search_by_index_and_short_query_does_not_browse_roster(self):
        self.assertContains(self.lookup("LK-IDX-001"), "Lookup Student")
        response = self.lookup("L")
        self.assertEqual(response.context["students"], [])
        self.assertNotContains(response, "Lookup Student")

    def test_missing_pass_does_not_claim_physical_presence(self):
        response = self.lookup()
        self.assertEqual(response.context["students"][0]["pass_status"]["state"], "none")
        self.assertContains(response, "No current pass")
        self.assertNotContains(response, "On Campus")

    def test_current_approved_pass_has_safe_status_not_private_notes(self):
        self.pass_for()
        response = self.lookup()
        self.assertEqual(response.context["students"][0]["pass_status"]["state"], "awaiting_exit")
        self.assertContains(response, "Medical")
        self.assertNotContains(response, "PRIVATE_DIAGNOSIS")
        self.assertNotContains(response, "PRIVATE_DESTINATION")
        self.assertNotContains(response, "/action/approve/")
        self.assertNotIn("reason", response.context["students"][0]["pass_status"])

    def test_recorded_departure_is_out_and_overdue_only_after_return_deadline(self):
        exeat = self.pass_for()
        ExeatMovement.objects.create(exeat=exeat, actual_departure=timezone.now() - timezone.timedelta(minutes=30))
        self.assertEqual(self.lookup().context["students"][0]["pass_status"]["state"], "out")
        Exeat.objects.filter(pk=exeat.pk).update(expected_return=timezone.now() - timezone.timedelta(minutes=1))
        self.assertEqual(self.lookup().context["students"][0]["pass_status"]["state"], "overdue")

    def test_expired_pass_without_departure_is_unverified_not_overdue_return(self):
        now = timezone.now()
        self.pass_for(departure=now - timezone.timedelta(hours=4), expected_return=now - timezone.timedelta(hours=2))
        response = self.lookup()
        self.assertEqual(response.context["students"][0]["pass_status"]["state"], "unverified")
        self.assertNotContains(response, "Overdue return")

    def test_pending_future_request_does_not_override_student_still_out(self):
        now = timezone.now()
        exeat = self.pass_for()
        ExeatMovement.objects.create(exeat=exeat, actual_departure=now - timezone.timedelta(minutes=30))
        self.pass_for(departure=now + timezone.timedelta(days=1), expected_return=now + timezone.timedelta(days=1, hours=2), status=Exeat.Status.PENDING)
        self.assertEqual(self.lookup().context["students"][0]["pass_status"]["state"], "out")

    def test_future_pass_is_not_current_authorization(self):
        now = timezone.now()
        self.pass_for(departure=now + timezone.timedelta(hours=1), expected_return=now + timezone.timedelta(hours=3))
        self.assertEqual(self.lookup().context["students"][0]["pass_status"]["state"], "scheduled")

    def test_reconciled_out_and_return_are_respected(self):
        exeat = self.pass_for()
        reconciliation = ExeatReconciliation.objects.create(
            exeat=exeat, outcome=ExeatReconciliation.Outcome.STUDENT_OUT,
            actual_departure=timezone.now() - timezone.timedelta(minutes=30),
            reason="PRIVATE_RECONCILIATION",
        )
        self.assertEqual(self.lookup().context["students"][0]["pass_status"]["state"], "out")
        reconciliation.outcome = ExeatReconciliation.Outcome.RETURNED
        reconciliation.actual_return = timezone.now()
        reconciliation.save()
        response = self.lookup()
        self.assertEqual(response.context["students"][0]["pass_status"]["state"], "returned")
        self.assertNotContains(response, "PRIVATE_RECONCILIATION")

    def test_unused_and_pending_passes_are_not_valid_authorization(self):
        exeat = self.pass_for()
        ExeatReconciliation.objects.create(exeat=exeat, outcome=ExeatReconciliation.Outcome.UNUSED, reason="Not travelled")
        self.pass_for(status=Exeat.Status.PENDING)
        self.assertEqual(self.lookup().context["students"][0]["pass_status"]["state"], "none")

    def test_completed_historical_pass_is_not_disclosed(self):
        now = timezone.now()
        exeat = self.pass_for(departure=now - timezone.timedelta(days=90), expected_return=now - timezone.timedelta(days=89))
        for evidence in ("gate", "reconciliation"):
            with self.subTest(evidence=evidence):
                if evidence == "gate":
                    ExeatMovement.objects.create(exeat=exeat, actual_departure=exeat.expected_departure, actual_return=exeat.expected_return)
                else:
                    ExeatMovement.objects.filter(exeat=exeat).delete()
                    ExeatReconciliation.objects.create(exeat=exeat, outcome=ExeatReconciliation.Outcome.RETURNED,
                        actual_departure=exeat.expected_departure, actual_return=exeat.expected_return, reason="Historical return")
                response = self.lookup()
                self.assertEqual(response.context["students"][0]["pass_status"], {"state": "none", "label": "No current pass"})
                self.assertNotContains(response, "Medical")

    def test_gate_return_within_current_pass_window_is_shown(self):
        exeat = self.pass_for()
        ExeatMovement.objects.create(exeat=exeat, actual_departure=exeat.expected_departure, actual_return=timezone.now())
        self.assertEqual(self.lookup().context["students"][0]["pass_status"]["state"], "returned")

    def test_global_search_respects_exeat_feature_for_own_passes(self):
        exeat = self.pass_for()
        Exeat.objects.filter(pk=exeat.pk).update(created_by=self.teacher)
        with patch("core.views.feature_enabled", return_value=False):
            response = self.client.get(reverse("core:global_search"), {"q": "Lookup"})
        self.assertEqual(response.context["exeats"], [])
        self.assertContains(response, "Lookup Student")
        self.assertNotContains(response, "PRIVATE_DESTINATION")
        self.assertNotContains(response, reverse("core:exeat_detail", args=[exeat.pk]))
        self.assertIn("no-store", response["Cache-Control"])
        with patch("core.views.feature_enabled", return_value=True):
            response = self.client.get(reverse("core:global_search"), {"q": "Lookup"})
        self.assertEqual([item.pk for item in response.context["exeats"]], [exeat.pk])

    def test_feature_disabled_hides_pass_information_but_keeps_lookup(self):
        self.pass_for()
        with patch("core.teacher_views.feature_enabled", return_value=False):
            response = self.lookup()
        self.assertEqual(response.context["students"][0]["pass_status"]["state"], "unavailable")
        self.assertNotContains(response, "Medical")

    def test_lookup_is_read_only_and_other_roles_cannot_use_teacher_route(self):
        response = self.client.post("/teacher/students/", {"q": "LK-001"})
        self.assertEqual(response.status_code, 405)
        UserProfile.objects.filter(user=self.teacher).update(role=StaffRole.GATE_OFFICER)
        self.assertEqual(self.client.get("/teacher/students/", {"q": "LK-001"}).status_code, 302)

    def test_global_search_teacher_without_house_uses_safe_lookup_links(self):
        response = self.client.get(reverse("core:global_search"), {"q": "Lookup"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Lookup Student")
        self.assertContains(response, "/teacher/students/")
        self.assertNotContains(response, reverse("core:student_record", args=[self.student.pk]))
        self.assertNotContains(response, "Lookup Completed Student")

    def test_teacher_photo_access_is_limited_to_active_students(self):
        from io import BytesIO
        from tempfile import TemporaryDirectory
        from PIL import Image
        from django.core.files.base import ContentFile
        from django.test import override_settings

        image = BytesIO()
        Image.new("RGB", (2, 2), "white").save(image, "PNG")
        with TemporaryDirectory() as directory, override_settings(MEDIA_ROOT=directory):
            self.student.photo.save("teacher-lookup.png", ContentFile(image.getvalue()))
            response = self.client.get(reverse("core:student_photo", args=[self.student.pk]))
            self.assertEqual(response.status_code, 200)
            self.assertEqual(b"".join(response.streaming_content), image.getvalue())
            response = self.client.get(reverse("core:student_photo", args=[self.completed.pk]))
            self.assertEqual(response.status_code, 404)

    def test_htmx_search_returns_only_results(self):
        response = self.lookup(HTTP_HX_REQUEST="true")
        self.assertContains(response, self.student.full_name)
        self.assertNotContains(response, "<!DOCTYPE html>")
        self.assertIn("no-store", response["Cache-Control"])

    def test_management_conduct_and_gate_routes_remain_denied(self):
        for route in ("student_registry", "student_create", "exeat_create", "conduct_list", "incident_create", "gate_security"):
            with self.subTest(route=route):
                response = self.client.get(reverse(f"core:{route}"))
                self.assertEqual(response.status_code, 302)
        for route in ("student_record", "student_edit"):
            self.assertEqual(self.client.get(reverse(f"core:{route}", args=[self.student.pk])).status_code, 302)

    def test_past_check_three_days_ago_shows_valid_pass_at_that_time(self):
        now = timezone.now()
        check_time = now - timezone.timedelta(days=3)
        self.pass_for(
            departure=check_time - timezone.timedelta(hours=1),
            expected_return=check_time + timezone.timedelta(hours=2),
        )
        at_param = check_time.strftime("%Y-%m-%dT%H:%M")
        response = self.lookup(at=at_param)
        self.assertContains(response, "Medical")
        self.assertNotContains(response, "Report absence")
        self.assertContains(response, "Showing pass status at")

    def test_past_check_without_pass_shows_no_pass_and_report_absence_button(self):
        now = timezone.now()
        check_time = now - timezone.timedelta(days=2)
        at_param = check_time.strftime("%Y-%m-%dT%H:%M")
        response = self.lookup(at=at_param)
        self.assertEqual(response.context["students"][0]["pass_status"]["state"], "none")
        self.assertContains(response, "No pass")
        self.assertContains(response, "Report absence")
        self.assertContains(response, f"student_id={self.student.id}&category=absent")

    def test_past_check_eight_days_ago_is_rejected_with_clear_message(self):
        now = timezone.now()
        check_time = now - timezone.timedelta(days=8)
        at_param = check_time.strftime("%Y-%m-%dT%H:%M")
        response = self.lookup(at=at_param)
        self.assertEqual(response.context["students"], [])
        self.assertContains(response, "Pass checks are limited to the last 7 days.")

    def test_past_check_in_future_is_rejected_with_clear_message(self):
        now = timezone.now()
        check_time = now + timezone.timedelta(hours=2)
        at_param = check_time.strftime("%Y-%m-%dT%H:%M")
        response = self.lookup(at=at_param)
        self.assertEqual(response.context["students"], [])
        self.assertContains(response, "Future times cannot be checked.")

    def test_past_check_before_term_started_is_rejected_with_clear_message(self):
        term = AcademicTerm.objects.filter(is_current=True).first()
        original_start = term.start_date
        try:
            AcademicTerm.objects.filter(pk=term.pk).update(start_date=timezone.localdate() - timezone.timedelta(days=1))
            check_time = timezone.now() - timezone.timedelta(days=3)
            at_param = check_time.strftime("%Y-%m-%dT%H:%M")
            response = self.lookup(at=at_param)
            self.assertEqual(response.context["students"], [])
            self.assertContains(response, "Cannot check a time before the current term started.")
        finally:
            AcademicTerm.objects.filter(pk=term.pk).update(start_date=original_start)

    def test_teacher_results_and_global_search_contain_no_guardian_details(self):
        response = self.lookup("LK-001")
        self.assertNotContains(response, "Lookup Guardian")
        self.assertNotContains(response, "+233241112233")
        self.assertNotContains(response, "tel:+233241112233")
        self.assertNotIn("guardian_name", response.context["students"][0])
        self.assertNotIn("guardian_phone", response.context["students"][0])

        search_resp = self.client.get(reverse("core:global_search"), {"q": "Lookup"})
        self.assertNotContains(search_resp, "Lookup Guardian")
        self.assertNotContains(search_resp, "+233241112233")
        self.assertNotContains(search_resp, "tel:+233241112233")

    def test_incident_create_preselects_absent_category_when_specified(self):
        absent_code, _ = DisciplinaryCode.objects.get_or_create(
            code="absent",
            defaults={
                "name": "Absent from class",
                "severity": "Minor",
                "default_action": "Counsel the student",
                "is_active": True,
            },
        )
        response = self.client.get(
            reverse("core:teacher_incident_create"),
            {"student_id": self.student.id, "category": "absent"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["selected_student"], self.student)
        self.assertEqual(response.context["form"].initial.get("code"), absent_code.pk)

    def test_seed_absent_from_class_migration_is_idempotent(self):
        from importlib import import_module
        from django.apps import apps
        migration_module = import_module("core.migrations.0072_seed_absent_from_class_conduct_category")
        seed_func = migration_module.seed_absent_from_class_category
        seed_func(apps, None)
        count_first = DisciplinaryCode.objects.filter(code="absent").count()
        self.assertEqual(count_first, 1)
        seed_func(apps, None)
        count_second = DisciplinaryCode.objects.filter(code="absent").count()
        self.assertEqual(count_second, 1)

    def test_gate_officer_cannot_view_completed_student_photo(self):
        gate_user = get_user_model().objects.create_user("gate-test-photo", password="test-password")
        UserProfile.objects.update_or_create(user=gate_user, defaults={"role": StaffRole.GATE_OFFICER})
        self.client.force_login(gate_user)

        from io import BytesIO
        from tempfile import TemporaryDirectory
        from PIL import Image
        from django.core.files.base import ContentFile
        from django.test import override_settings

        image = BytesIO()
        Image.new("RGB", (2, 2), "white").save(image, "PNG")
        with TemporaryDirectory() as directory, override_settings(MEDIA_ROOT=directory):
            self.student.photo.save("active-gate.png", ContentFile(image.getvalue()))
            self.completed.refresh_from_db()
            self.completed.photo.save("completed-gate.png", ContentFile(image.getvalue()), save=False)
            Student.objects.filter(pk=self.completed.pk).update(
                photo=self.completed.photo.name,
                status=Student.EnrollmentStatus.COMPLETED,
            )

            res_active = self.client.get(reverse("core:student_photo", args=[self.student.pk]))
            self.assertEqual(res_active.status_code, 200)

            res_completed = self.client.get(reverse("core:student_photo", args=[self.completed.pk]))
            self.assertEqual(res_completed.status_code, 404)

        self.client.force_login(self.teacher)
