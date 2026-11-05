"""The pending-approvals hub must render for every role that may approve exeats.

Regression under test: ``get_exeat_queue_stats`` passed a ``Q`` object into
``student__house_id__in`` for administrator and senior-housemaster accounts,
which PostgreSQL rejects, so the hub 500ed for exactly the accounts that run it.
"""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from core.models import (
    AcademicTerm,
    AcademicYear,
    Dormitory,
    Exeat,
    ExeatMovement,
    House,
    HouseMaster,
    Programme,
    StaffRole,
    Student,
    get_user_profile,
)

User = get_user_model()


class ApprovalsHubFixture:
    def setUp(self):
        self.year = AcademicYear.objects.create(
            start_date=timezone.now().date(),
            end_date=timezone.now().date() + timezone.timedelta(days=300),
            is_current=True,
        )
        self.term = AcademicTerm.objects.create(
            academic_year=self.year,
            term=AcademicTerm.TermChoice.TERM_1,
            level=AcademicTerm.LevelChoice.ALL,
            start_date=timezone.now().date(),
            end_date=timezone.now().date() + timezone.timedelta(days=90),
            is_current=True,
        )
        self.house = House.objects.create(name="Volta House")
        self.dormitory = Dormitory.objects.create(
            house=self.house,
            name="Volta Block A",
            gender=Dormitory.GenderBlock.MALE,
            capacity=60,
        )
        self.programme = Programme.objects.create(name="General Arts", code="GA")
        self.student = self.make_student(
            "SHS-2026-HUB-1",
            "Kwabena Osei",
            Student.Gender.MALE,
            self.house,
            self.dormitory,
        )
        self.exeat = Exeat.objects.create(
            student=self.student,
            academic_term=self.term,
            exeat_type=Exeat.ExeatType.TOWN,
            expected_departure=timezone.now() + timezone.timedelta(hours=1),
            expected_return=timezone.now() + timezone.timedelta(hours=4),
            destination="Town",
            reason="Weekend leave",
            status=Exeat.Status.PENDING,
        )

    def make_student(self, admission_no, full_name, gender, house, dormitory):
        return Student.objects.create(
            admission_no=admission_no,
            index_number=f"IDX-{admission_no}",
            full_name=full_name,
            gender=gender,
            date_of_birth=timezone.now().date() - timezone.timedelta(days=365 * 16),
            programme=self.programme,
            residency=Student.ResidencyStatus.BOARDING,
            house=house,
            dormitory=dormitory,
        )

    def log_in(self, username, role, house=None):
        user = User.objects.create_user(username=username, password="password123")
        profile = get_user_profile(user)
        profile.role = role
        profile.save(update_fields=["role"])
        if house is not None:
            HouseMaster.objects.create(
                user=user,
                full_name=f"Mr {username}",
                staff_id=f"HM-{username}",
                phone_number="0244000001",
                house=house,
            )
        self.client.force_login(user)
        return user


class ApprovalsHubApproverRoleTests(ApprovalsHubFixture, TestCase):
    def test_admin_sees_the_pending_pass_in_the_approvals_hub(self):
        self.log_in("hub_admin", StaffRole.ADMIN)

        response = self.client.get("/exeats/pending-approvals/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.exeat.exeat_number)

    def test_senior_housemaster_sees_the_pending_pass_in_the_approvals_hub(self):
        self.log_in("hub_senior", StaffRole.SENIOR_HOUSEMASTER)

        response = self.client.get("/exeats/pending-approvals/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.exeat.exeat_number)

    def test_superuser_sees_the_pending_pass_in_the_approvals_hub(self):
        user = User.objects.create_superuser(
            username="hub_root", email="hub-root@example.com", password="password123"
        )
        self.client.force_login(user)

        response = self.client.get("/exeats/pending-approvals/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.exeat.exeat_number)


class ApprovalsHubOverdueScopingTests(ApprovalsHubFixture, TestCase):
    """The overdue-returns card keeps school-wide authority, house masters see their own."""

    def setUp(self):
        super().setUp()
        self.other_house = House.objects.create(name="Anany House")
        other_dormitory = Dormitory.objects.create(
            house=self.other_house,
            name="Anany Block B",
            gender=Dormitory.GenderBlock.FEMALE,
            capacity=60,
        )
        approver = HouseMaster.objects.create(
            full_name="Mr Approver",
            staff_id="HM-HUB-APPROVER",
            phone_number="0244000009",
            house=self.other_house,
        )
        overdue = Exeat.objects.create(
            student=self.make_student(
                "SHS-2026-HUB-2",
                "Ama Serwaa",
                Student.Gender.FEMALE,
                self.other_house,
                other_dormitory,
            ),
            academic_term=self.term,
            exeat_type=Exeat.ExeatType.TOWN,
            expected_departure=timezone.now() - timezone.timedelta(hours=6),
            expected_return=timezone.now() - timezone.timedelta(hours=2),
            destination="Town",
            reason="Market run",
            status=Exeat.Status.APPROVED,
            approved_by=approver,
        )
        ExeatMovement.objects.create(
            exeat=overdue,
            actual_departure=timezone.now() - timezone.timedelta(hours=6),
        )

    def test_housemaster_overdue_count_excludes_other_houses(self):
        self.log_in("hub_hm", StaffRole.HOUSEMASTER, house=self.house)

        response = self.client.get("/exeats/pending-approvals/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["stats"]["overdue_returns"], 0)

    def test_admin_overdue_count_covers_every_house(self):
        self.log_in("hub_admin_2", StaffRole.ADMIN)

        response = self.client.get("/exeats/pending-approvals/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["stats"]["overdue_returns"], 1)
