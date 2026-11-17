"""Comprehensive tests for House & Dorms Boarding Roster consolidation,
scoped house links & breadcrumbs, placement modal, bulk room assignment,
individual/dual bunk bed allocation, and advanced roster filters.
"""

import json
import uuid

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from core.models import (
    ClassGroup,
    Dormitory,
    DormitoryRoom,
    House,
    HouseMaster,
    Programme,
    StaffRole,
    Student,
    UserProfile,
)
from core.services.placement import (
    allocate_room_beds,
    assign_students_to_room,
    build_room_bunk_layout,
)


class HouseRosterAndPlacementWorkflowTests(TestCase):
    """Tests covering Requirements 1–4 of the Houses & Dorms Boarding Roster upgrade."""

    @classmethod
    def setUpTestData(cls):
        cls.programme_arts = Programme.objects.create(name="General Arts", code="GA")
        cls.programme_sci = Programme.objects.create(name="General Science", code="GS")
        cls.class_1a1 = ClassGroup.objects.create(
            name="1A1", programme=cls.programme_arts
        )
        cls.class_2s1 = ClassGroup.objects.create(
            name="2S1", programme=cls.programme_sci
        )

        cls.house_one = House.objects.create(name="House One (Red)", display_order=1)
        cls.house_four = House.objects.create(
            name="House Four (Green)", display_order=4
        )

        cls.dorm_boys_h4 = Dormitory.objects.create(
            house=cls.house_four,
            name="House Four (Boys Dormitory)",
            gender=Dormitory.GenderBlock.MALE,
            capacity=20,
        )
        cls.dorm_girls_h4 = Dormitory.objects.create(
            house=cls.house_four,
            name="House Four (Girls Dormitory)",
            gender=Dormitory.GenderBlock.FEMALE,
            capacity=20,
        )
        cls.room_a = DormitoryRoom.objects.create(
            dormitory=cls.dorm_boys_h4,
            name="Room A",
            capacity=4,
        )
        cls.room_b = DormitoryRoom.objects.create(
            dormitory=cls.dorm_boys_h4,
            name="Room B",
            capacity=2,
        )

        cls.dorm_boys_h1 = Dormitory.objects.create(
            house=cls.house_one,
            name="House One (Boys Dormitory)",
            gender=Dormitory.GenderBlock.MALE,
            capacity=20,
        )

        # Users across roles
        cls.admin_user = cls._make_user("admin_staff", StaffRole.ADMIN)
        cls.shm_user = cls._make_user("shm_staff", StaffRole.SENIOR_HOUSEMASTER)
        cls.hm_h4 = cls._make_user(
            "hm_house4", StaffRole.HOUSEMASTER, house=cls.house_four
        )
        cls.hm_h1 = cls._make_user(
            "hm_house1", StaffRole.HOUSEMASTER, house=cls.house_one
        )
        cls.tutor_h4 = cls._make_user(
            "tutor_house4", StaffRole.HOUSE_TUTOR, house=cls.house_four
        )

        # Boarders in House Four
        cls.boarder_1 = Student.objects.create(
            admission_no="ATS-2026-277",
            index_number="IDX-2026-277",
            full_name="ABDUL RAZAK ANAS",
            gender=Student.Gender.MALE,
            programme=cls.programme_arts,
            class_group=cls.class_1a1,
            house=cls.house_four,
            dormitory=cls.dorm_boys_h4,
            residency=Student.ResidencyStatus.BOARDING,
        )
        cls.boarder_2 = Student.objects.create(
            admission_no="ATS-2026-697",
            index_number="IDX-2026-697",
            full_name="ABDULAI MOHAMMED",
            gender=Student.Gender.MALE,
            programme=cls.programme_sci,
            class_group=cls.class_2s1,
            house=cls.house_four,
            dormitory=cls.dorm_boys_h4,
            residency=Student.ResidencyStatus.BOARDING,
        )
        cls.boarder_3 = Student.objects.create(
            admission_no="ATS-2026-266",
            index_number="IDX-2026-266",
            full_name="ABRAHAM TABIYARI",
            gender=Student.Gender.MALE,
            programme=cls.programme_arts,
            class_group=cls.class_1a1,
            house=cls.house_four,
            dormitory=cls.dorm_boys_h4,
            residency=Student.ResidencyStatus.BOARDING,
        )
        cls.female_boarder = Student.objects.create(
            admission_no="ATS-2026-800",
            index_number="IDX-2026-800",
            full_name="AMA SERWAA",
            gender=Student.Gender.FEMALE,
            programme=cls.programme_arts,
            class_group=cls.class_1a1,
            house=cls.house_four,
            dormitory=cls.dorm_girls_h4,
            residency=Student.ResidencyStatus.BOARDING,
        )
        cls.other_house_boarder = Student.objects.create(
            admission_no="ATS-2026-101",
            index_number="IDX-2026-101",
            full_name="KOFI MENSAH",
            gender=Student.Gender.MALE,
            programme=cls.programme_arts,
            class_group=cls.class_1a1,
            house=cls.house_one,
            dormitory=cls.dorm_boys_h1,
            residency=Student.ResidencyStatus.BOARDING,
        )

    @classmethod
    def _make_user(cls, username, role, house=None):
        user = User.objects.create_user(
            username=username, password="secure-password-123"
        )
        UserProfile.objects.update_or_create(user=user, defaults={"role": role})
        if house is not None:
            HouseMaster.objects.create(
                user=user,
                full_name=f"Staff {username}",
                staff_id=f"ID-{username}",
                phone_number="+233200000099",
                house=house,
                is_senior_housemaster=(role == StaffRole.SENIOR_HOUSEMASTER),
            )
        return user

    def test_admin_and_senior_housemaster_see_all_houses_and_breadcrumbs(self):
        for user in (self.admin_user, self.shm_user):
            with self.subTest(user=user.username):
                self.client.force_login(user)
                response = self.client.get(
                    reverse("core:house_roster", args=[self.house_four.pk])
                )
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, "Houses &amp; Dorms")
                self.assertContains(response, self.house_four.name)
                self.assertContains(response, "Boarding Roster &amp; Placement")
                # Sidebar links both houses for Admin / Senior Housemaster
                self.assertContains(
                    response,
                    reverse("core:house_roster", args=[self.house_one.pk]),
                )
                self.assertContains(
                    response,
                    reverse("core:house_roster", args=[self.house_four.pk]),
                )

    def test_housemaster_sees_only_own_house_under_houses_and_dorms(self):
        self.client.force_login(self.hm_h4)
        response = self.client.get(
            reverse("core:house_roster", args=[self.house_four.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response, reverse("core:house_roster", args=[self.house_four.pk])
        )
        self.assertNotContains(
            response, reverse("core:house_roster", args=[self.house_one.pk])
        )

        # Attempting to open another house's roster returns 404
        forbidden = self.client.get(
            reverse("core:house_roster", args=[self.house_one.pk])
        )
        self.assertEqual(forbidden.status_code, 404)

    def test_placement_notification_points_to_scoped_house_roster(self):
        self.client.force_login(self.hm_h4)
        response = self.client.get(reverse("core:dashboard"))
        expected_url = (
            f"{reverse('core:house_roster', args=[self.house_four.pk])}?placement=unplaced"
        )
        self.assertEqual(response.context["placement_target_url"], expected_url)
        self.assertContains(response, expected_url)

    def test_invalid_house_query_param_does_not_crash(self):
        self.client.force_login(self.admin_user)
        response = self.client.get(
            reverse("core:house_student_roster"), {"house": "not-a-valid-uuid"}
        )
        self.assertEqual(response.status_code, 200)

    def test_single_student_placement_modal_htmx_get_and_post(self):
        self.client.force_login(self.hm_h4)
        url = reverse("core:house_student_assignment", args=[self.boarder_1.pk])

        # HTMX GET opens modal partial
        modal_res = self.client.get(url, {"modal": "1"}, HTTP_HX_REQUEST="true")
        self.assertEqual(modal_res.status_code, 200)
        self.assertTemplateUsed(
            modal_res, "core/students/partials/placement_modal.html"
        )
        self.assertContains(modal_res, self.boarder_1.full_name)

        # HTMX POST saves placement and triggers placementSaved + showToast
        post_res = self.client.post(
            url,
            {
                "dormitory": str(self.dorm_boys_h4.pk),
                "room": str(self.room_a.pk),
                "bed_number": "1",
            },
            HTTP_HX_REQUEST="true",
        )
        self.assertEqual(post_res.status_code, 204)
        triggers = json.loads(post_res["HX-Trigger"])
        self.assertIn("placementSaved", triggers)
        self.assertIn("showToast", triggers)

        self.boarder_1.refresh_from_db()
        self.assertEqual(self.boarder_1.room, self.room_a)
        self.assertEqual(self.boarder_1.bed_number, 1)

    def test_bulk_room_assignment_and_dual_or_individual_bed_allocation(self):
        self.client.force_login(self.hm_h4)
        bulk_url = reverse(
            "core:house_bulk_room_assignment", args=[self.house_four.pk]
        )

        # Assign boarder_1, boarder_2, boarder_3 to Room A in bulk
        student_ids_csv = ",".join(
            str(s.pk) for s in (self.boarder_1, self.boarder_2, self.boarder_3)
        )
        res = self.client.post(
            bulk_url,
            {
                "save_bulk": "1",
                "student_ids": student_ids_csv,
                "dormitory": str(self.dorm_boys_h4.pk),
                "room": str(self.room_a.pk),
            },
            HTTP_HX_REQUEST="true",
        )
        self.assertEqual(res.status_code, 204)
        for student in (self.boarder_1, self.boarder_2, self.boarder_3):
            student.refresh_from_db()
            self.assertEqual(student.room, self.room_a)
            self.assertIsNone(student.bed_number)

        # Now allocate beds dually (Bunk 1 -> Slots 1 & 2) for boarder_1 and boarder_2
        beds_url = reverse(
            "core:house_room_bed_allocation",
            args=[self.house_four.pk, self.room_a.pk],
        )
        dual_res = self.client.post(
            beds_url,
            {
                "mode": "dual",
                "bunk_number": "1",
                "upper_student_id": str(self.boarder_1.pk),
                "lower_student_id": str(self.boarder_2.pk),
            },
            HTTP_HX_REQUEST="true",
        )
        self.assertEqual(dual_res.status_code, 204)
        self.boarder_1.refresh_from_db()
        self.boarder_2.refresh_from_db()
        self.assertEqual(self.boarder_1.bed_number, 1)
        self.assertEqual(self.boarder_2.bed_number, 2)

        # And allocate boarder_3 individually (or via autofill) to Slot 3
        indiv_res = self.client.post(
            beds_url,
            {
                "mode": "individual",
                f"bed_{self.boarder_1.pk}": "1",
                f"bed_{self.boarder_2.pk}": "2",
                f"bed_{self.boarder_3.pk}": "3",
            },
            HTTP_HX_REQUEST="true",
        )
        self.assertEqual(indiv_res.status_code, 204)
        self.boarder_3.refresh_from_db()
        self.assertEqual(self.boarder_3.bed_number, 3)

        bunks = build_room_bunk_layout(self.room_a)
        self.assertEqual(len(bunks), 2)
        self.assertEqual(bunks[0]["upper"]["occupant"], self.boarder_1)
        self.assertEqual(bunks[0]["lower"]["occupant"], self.boarder_2)
        self.assertEqual(bunks[1]["upper"]["occupant"], self.boarder_3)
        self.assertIsNone(bunks[1]["lower"]["occupant"])

    def test_bulk_room_assignment_rejects_capacity_overflow(self):
        # Room B has capacity 2; assigning 3 boarders must raise ValidationError and roll back
        with self.assertRaises(Exception):
            assign_students_to_room(
                [self.boarder_1, self.boarder_2, self.boarder_3],
                self.room_b,
                house=self.house_four,
            )
        self.boarder_1.refresh_from_db()
        self.assertIsNone(self.boarder_1.room)

    def test_advanced_filters_narrow_house_roster(self):
        self.client.force_login(self.hm_h4)
        roster_url = reverse("core:house_roster", args=[self.house_four.pk])

        # Filter by Form 2 (2S1)
        res_f2 = self.client.get(roster_url, {"form_level": "2"})
        self.assertEqual(res_f2.status_code, 200)
        self.assertContains(res_f2, self.boarder_2.full_name)
        self.assertNotContains(res_f2, self.boarder_1.full_name)

        # Filter by Female gender
        res_female = self.client.get(
            roster_url, {"gender": Student.Gender.FEMALE}
        )
        self.assertEqual(res_female.status_code, 200)
        self.assertContains(res_female, self.female_boarder.full_name)
        self.assertNotContains(res_female, self.boarder_1.full_name)

        # Filter by Programme
        res_sci = self.client.get(
            roster_url, {"programme": str(self.programme_sci.pk)}
        )
        self.assertEqual(res_sci.status_code, 200)
        self.assertContains(res_sci, self.boarder_2.full_name)
        self.assertNotContains(res_sci, self.boarder_3.full_name)

    def test_vacate_bed_and_room_plus_audit_trail_and_bunk_chart(self):
        from core.models import AuditEvent

        self.client.force_login(self.hm_h4)
        url = reverse("core:house_student_assignment", args=[self.boarder_1.pk])

        # Place boarder_1 into Room A, Bed 1
        self.client.post(
            url,
            {
                "dormitory": str(self.dorm_boys_h4.pk),
                "room": str(self.room_a.pk),
                "bed_number": "1",
            },
            HTTP_HX_REQUEST="true",
        )
        self.boarder_1.refresh_from_db()
        self.assertEqual(self.boarder_1.bed_number, 1)
        self.assertTrue(
            AuditEvent.objects.filter(
                target_type="StudentPlacement",
                target_id=str(self.boarder_1.pk),
            ).exists()
        )

        # Printable bunk chart HTML and CSV export
        chart_url = reverse("core:house_bunk_chart", args=[self.house_four.pk])
        chart_res = self.client.get(chart_url)
        self.assertEqual(chart_res.status_code, 200)
        self.assertContains(chart_res, self.boarder_1.full_name)

        csv_res = self.client.get(chart_url, {"format": "csv"})
        self.assertEqual(csv_res.status_code, 200)
        self.assertEqual(csv_res["Content-Type"], "text/csv")
        self.assertIn(self.boarder_1.full_name, csv_res.content.decode())

        # Vacate bed only
        vacate_bed_res = self.client.post(
            url,
            {"placement_action": "vacate_bed"},
            HTTP_HX_REQUEST="true",
        )
        self.assertEqual(vacate_bed_res.status_code, 204)
        self.boarder_1.refresh_from_db()
        self.assertEqual(self.boarder_1.room, self.room_a)
        self.assertIsNone(self.boarder_1.bed_number)

        # Vacate room
        vacate_room_res = self.client.post(
            url,
            {"placement_action": "vacate_room"},
            HTTP_HX_REQUEST="true",
        )
        self.assertEqual(vacate_room_res.status_code, 204)
        self.boarder_1.refresh_from_db()
        self.assertIsNone(self.boarder_1.room)
        self.assertIsNone(self.boarder_1.bed_number)

    def test_simplified_dashboard_and_roster_views(self):
        # 1. Campus Dashboard dorm occupancy wording
        self.client.force_login(self.admin_user)
        dash_res = self.client.get(reverse("core:dashboard"))
        self.assertEqual(dash_res.status_code, 200)
        self.assertContains(dash_res, "Dorm occupancy")
        # boarders without beds are not counted as occupying beds
        self.assertContains(dash_res, "placed in beds")

        # 2. Houses Overview (/houses/)
        houses_res = self.client.get(reverse("core:house_list"))
        self.assertEqual(houses_res.status_code, 200)
        self.assertContains(houses_res, "Boarding Roster &amp; Bunks")
        # Redundant warning banner removed
        self.assertNotContains(houses_res, "Boarding records need placement")

        # 3. House Roster (/houses/<pk>/roster/)
        roster_res = self.client.get(
            reverse("core:house_roster", args=[self.house_four.pk])
        )
        self.assertEqual(roster_res.status_code, 200)
        # Simplified 4 tabs
        self.assertContains(roster_res, "Needs Placement")
        self.assertContains(roster_res, "Fully Placed")
        self.assertContains(roster_res, "All Students")
        self.assertContains(roster_res, "Day Students")
        # Collapsible room occupancy strip
        self.assertContains(roster_res, "Rooms &amp; Bunk Allocation")
        # Streamlined table column
        self.assertContains(roster_res, "Student &amp; Class")


