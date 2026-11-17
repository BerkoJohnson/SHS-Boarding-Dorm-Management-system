from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse

from core.api.tests.factories import (
    create_house,
    create_school,
    create_staff,
    create_student,
)
from core.models import (
    Dormitory,
    RollCallEntry,
    RollCallSession,
    StaffRole,
    UserProfile,
)


class RollCallDormitoryScopeTests(TestCase):
    def setUp(self):
        create_school()
        self.house = create_house("Unity House")
        self.second_boys_block = Dormitory.objects.create(
            house=self.house,
            name="Second Boys Block",
            gender=Dormitory.GenderBlock.MALE,
            capacity=50,
        )
        self.boy_one = create_student(
            "RC-DORM-001", full_name="Kwame Asare", house=self.house
        )
        self.boy_two = create_student(
            "RC-DORM-002",
            full_name="Kofi Mensah",
            house=self.house,
            dormitory=self.second_boys_block,
        )
        self.girl = create_student(
            "RC-DORM-003", full_name="Ama Boateng", house=self.house, gender="female"
        )
        self.admin = create_staff("dorm-admin", role=StaffRole.ADMIN)
        self.boys_staff = create_staff(
            "block-housemaster",
            role=StaffRole.HOUSEMASTER,
            house=self.house,
        )
        self.boys_staff.profile.roll_call_dormitories.set([self.boy_one.dormitory])
        self.senior = create_staff(
            "dorm-senior",
            role=StaffRole.SENIOR_HOUSEMASTER,
            senior=True,
        )

    def _start(self, dormitory):
        return self.client.post(
            reverse("core:roll_call_create"),
            {
                "dormitory": str(dormitory.pk),
                "session_type": RollCallSession.SessionType.EVENING,
            },
        )

    @patch("core.views.validate_roll_call_start_time")
    def test_roll_call_sessions_cover_only_the_selected_dormitory(self, _validate):
        self.client.force_login(self.admin)

        boys_response = self._start(self.boy_one.dormitory)
        second_block_response = self._start(self.second_boys_block)
        girls_response = self._start(self.girl.dormitory)

        self.assertEqual(boys_response.status_code, 302)
        self.assertEqual(second_block_response.status_code, 302)
        self.assertEqual(girls_response.status_code, 302)
        boys = RollCallSession.objects.get(dormitory=self.boy_one.dormitory)
        second_block = RollCallSession.objects.get(dormitory=self.second_boys_block)
        girls = RollCallSession.objects.get(dormitory=self.girl.dormitory)
        self.assertSetEqual(
            set(boys.entries.values_list("student_id", flat=True)),
            {self.boy_one.pk},
        )
        self.assertSetEqual(
            set(second_block.entries.values_list("student_id", flat=True)),
            {self.boy_two.pk},
        )
        self.assertSetEqual(
            set(girls.entries.values_list("student_id", flat=True)),
            {self.girl.pk},
        )

    @patch("core.views.validate_roll_call_start_time")
    def test_staff_assignment_limits_session_list_and_entry_actions(self, _validate):
        self.client.force_login(self.admin)
        self._start(self.boy_one.dormitory)
        self._start(self.second_boys_block)
        self._start(self.girl.dormitory)
        girls = RollCallSession.objects.get(dormitory=self.girl.dormitory)
        girl_entry = girls.entries.get(student=self.girl)

        self.client.force_login(self.boys_staff)
        page = self.client.get(reverse("core:roll_call_sessions"))
        self.assertEqual(page.status_code, 200)
        self.assertEqual(
            list(page.context["available_roll_call_dormitories"]),
            [self.boy_one.dormitory],
        )
        self.assertContains(page, self.boy_one.full_name)
        self.assertContains(page, self.boy_one.dormitory.name)
        self.assertNotContains(page, self.boy_two.full_name)
        self.assertNotContains(page, self.girl.full_name)

        update = self.client.post(
            reverse("core:roll_call_update_entry", args=[girl_entry.pk]),
            {"status": RollCallEntry.Status.PRESENT},
        )
        self.assertEqual(update.status_code, 404)

        start_unassigned = self._start(self.second_boys_block)
        self.assertEqual(start_unassigned.status_code, 404)
        self.assertEqual(
            RollCallSession.objects.filter(
                dormitory=self.second_boys_block,
                status=RollCallSession.Status.IN_PROGRESS,
            ).count(),
            1,
        )

    def test_senior_housemaster_can_assign_multiple_dormitories_to_staff(self):
        self.client.force_login(self.senior)
        page = self.client.get(reverse("core:roll_call_staff_accounts"))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "Roll Call Staff")
        self.assertNotContains(page, "School Years")

        response = self.client.post(
            reverse("core:roll_call_staff_accounts"),
            {
                "username": "multi-dorm-tutor",
                "first_name": "Abena",
                "last_name": "Owusu",
                "email": "",
                "phone_number": "",
                "role": StaffRole.HOUSE_TUTOR,
                "roll_call_dormitories": [
                    str(self.boy_one.dormitory_id),
                    str(self.second_boys_block.pk),
                ],
                "password": "temporary-test-password",
                "is_active": "on",
            },
        )
        self.assertRedirects(response, reverse("core:roll_call_staff_accounts"))
        profile = UserProfile.objects.get(user__username="multi-dorm-tutor")
        self.assertEqual(profile.role, StaffRole.HOUSE_TUTOR)
        self.assertSetEqual(
            set(profile.roll_call_dormitories.values_list("pk", flat=True)),
            {self.boy_one.dormitory_id, self.second_boys_block.pk},
        )

        escalation = self.client.post(
            reverse("core:roll_call_staff_accounts"),
            {
                "username": "escalated-admin",
                "first_name": "Test",
                "last_name": "Admin",
                "email": "",
                "phone_number": "",
                "role": StaffRole.ADMIN,
                "password": "temporary-test-password",
                "is_active": "on",
            },
        )
        self.assertEqual(escalation.status_code, 200)
        from django.contrib.auth import get_user_model

        self.assertFalse(
            get_user_model().objects.filter(username="escalated-admin").exists()
        )
