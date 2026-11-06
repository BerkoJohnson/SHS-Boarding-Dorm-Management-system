from datetime import datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from core.forms import ExeatDateTimeField, ExeatRequestForm
from core.models import (
    Dormitory,
    Exeat,
    House,
    HouseMaster,
    Programme,
    Student,
)
from core.services.exeat_times import in_allowed_exeat_window
from core.services.gate_movements import record_gate_departure, record_gate_return
from core.testing import create_active_calendar


@override_settings(
    EXEAT_TIME_ZONE="UTC",
    EXEAT_ALLOWED_START_HOUR=5,
    EXEAT_ALLOWED_END_HOUR=18,
)
class ExeatNightWindowValidationTests(SimpleTestCase):
    def test_allowed_window_includes_start_and_excludes_end(self):
        zone = ZoneInfo("UTC")

        self.assertFalse(
            in_allowed_exeat_window(datetime(2026, 6, 1, 4, 59, tzinfo=zone))
        )
        self.assertTrue(
            in_allowed_exeat_window(datetime(2026, 6, 1, 5, 0, tzinfo=zone))
        )
        self.assertTrue(
            in_allowed_exeat_window(datetime(2026, 6, 1, 17, 59, tzinfo=zone))
        )
        self.assertFalse(
            in_allowed_exeat_window(datetime(2026, 6, 1, 18, 0, tzinfo=zone))
        )
        self.assertFalse(
            in_allowed_exeat_window(datetime(2026, 6, 1, 23, 10, tzinfo=zone))
        )

    def test_schedule_model_validation_rejects_night_times(self):
        exeat = Exeat(
            expected_departure=datetime(2026, 6, 1, 4, 59, tzinfo=ZoneInfo("UTC")),
            expected_return=datetime(2026, 6, 1, 18, 0, tzinfo=ZoneInfo("UTC")),
        )

        with patch("tenancy.entitlements.feature_enabled", return_value=True):
            with self.assertRaises(ValidationError) as error:
                exeat.clean()

        self.assertIn("expected_departure", error.exception.message_dict)
        self.assertIn("expected_return", error.exception.message_dict)

    def test_emergency_override_can_keep_night_schedule(self):
        exeat = Exeat(
            expected_departure=datetime(2026, 6, 1, 23, 10, tzinfo=ZoneInfo("UTC")),
            expected_return=datetime(2026, 6, 2, 2, 30, tzinfo=ZoneInfo("UTC")),
            is_emergency_override=True,
        )

        with patch("tenancy.entitlements.feature_enabled", return_value=True):
            exeat.clean()

    @override_settings(EXEAT_TIME_ZONE="Asia/Tokyo", TIME_ZONE="UTC")
    def test_schedule_form_field_parses_and_displays_in_exeat_timezone(self):
        field = ExeatDateTimeField()
        parsed = field.clean("2026-06-01T05:30")

        self.assertEqual(parsed.utcoffset().total_seconds(), 9 * 60 * 60)
        self.assertEqual(field.prepare_value(parsed), "2026-06-01T05:30")

    def test_request_form_defaults_to_valid_local_schedule(self):
        form = ExeatRequestForm()
        departure = form.fields["expected_departure"].clean(
            form.initial["expected_departure"]
        )
        expected_return = form.fields["expected_return"].clean(
            form.initial["expected_return"]
        )

        self.assertTrue(in_allowed_exeat_window(departure))
        self.assertTrue(in_allowed_exeat_window(expected_return))
        self.assertGreater(expected_return, departure)
        self.assertIn("05:00-18:00", form.fields["expected_departure"].help_text)


@override_settings(
    EXEAT_TIME_ZONE="UTC",
    EXEAT_ALLOWED_START_HOUR=5,
    EXEAT_ALLOWED_END_HOUR=18,
)
class ExeatNightWindowGateTests(TestCase):
    def setUp(self):
        create_active_calendar()
        self.house = House.objects.create(name="Night Window House")
        self.dormitory = Dormitory.objects.create(
            house=self.house,
            name="Night Window Dorm",
            gender=Dormitory.GenderBlock.MALE,
        )
        programme = Programme.objects.create(name="Night Window Programme")
        student = Student.objects.create(
            admission_no="NW-001",
            index_number="NW-IDX-001",
            full_name="Night Window Student",
            gender=Student.Gender.MALE,
            programme=programme,
            house=self.house,
            dormitory=self.dormitory,
        )
        approver = HouseMaster.objects.create(
            full_name="Night Window Approver",
            staff_id="NW-HM",
            phone_number="+233200000099",
            house=self.house,
        )
        zone = ZoneInfo("UTC")
        today = timezone.localdate()
        self.departure_at = datetime(
            today.year, today.month, today.day, 6, 0, tzinfo=zone
        )
        self.return_at = datetime(
            today.year, today.month, today.day, 17, 0, tzinfo=zone
        )
        self.exeat = Exeat.objects.create(
            student=student,
            exeat_type=Exeat.ExeatType.TOWN,
            reason="Approved visit",
            destination="Town",
            expected_departure=self.departure_at,
            expected_return=self.return_at,
            status=Exeat.Status.APPROVED,
            approved_by=approver,
        )
        self.actor = get_user_model().objects.create_user(username="night-window-gate")

    def test_gate_departure_is_blocked_outside_window_unless_override(self):
        night_departure = self.departure_at.replace(hour=21)

        with self.assertRaisesMessage(ValueError, "before 18:00 school time"):
            record_gate_departure(
                self.exeat,
                actor=self.actor,
                recorded_by="Night Officer",
                at=night_departure,
            )

        self.exeat.is_emergency_override = True
        self.exeat.save(update_fields=["is_emergency_override"])
        movement, recorded, _ = record_gate_departure(
            self.exeat,
            actor=self.actor,
            recorded_by="Night Officer",
            at=night_departure,
        )

        self.assertTrue(recorded)
        self.assertEqual(movement.actual_departure, night_departure)

    def test_late_gate_return_is_not_blocked_by_departure_window(self):
        record_gate_departure(
            self.exeat,
            actor=self.actor,
            recorded_by="Day Officer",
            at=self.departure_at,
        )

        movement, recorded = record_gate_return(
            self.exeat,
            actor=self.actor,
            recorded_by="Night Officer",
            at=self.return_at.replace(hour=21, minute=30),
        )

        self.assertTrue(recorded)
        self.assertEqual(
            movement.actual_return,
            self.return_at.replace(hour=21, minute=30),
        )
