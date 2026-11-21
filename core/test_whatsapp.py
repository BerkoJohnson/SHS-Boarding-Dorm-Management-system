import hashlib
import hmac
import json
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.test import Client, RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from core.forms import StudentRegistrationForm
from core.models import (
    ClassGroup,
    Dormitory,
    Exeat,
    GroupSMSCampaign,
    Guardian,
    House,
    HouseMaster,
    Programme,
    SMSConfiguration,
    StaffRole,
    Student,
    UserProfile,
    WhatsAppConfiguration,
    WhatsAppDelivery,
)
from core.services.whatsapp import (
    enqueue_exeat_event_whatsapp,
    enqueue_group_campaign_whatsapp,
    send_whatsapp_template,
    whatsapp_configuration_errors,
)
from core.testing import create_active_calendar
from core.views import _save_staff_account

User = get_user_model()


@override_settings(
    TENANCY_ENABLED=False,
    WHATSAPP_ACCESS_TOKEN="test-token",
    WHATSAPP_PHONE_NUMBER_ID="123456789",
    WHATSAPP_APP_SECRET="test-app-secret",
    WHATSAPP_VERIFY_TOKEN="test-verify-token",
    WHATSAPP_GRAPH_API_VERSION="v21.0",
    WHATSAPP_TEMPLATE_LANGUAGE="en_US",
)
class WhatsAppIntegrationTests(TestCase):
    def setUp(self):
        create_active_calendar()
        self.house = House.objects.create(name="WhatsApp House")
        self.dormitory = Dormitory.objects.create(
            house=self.house,
            name="WhatsApp Dormitory",
            gender=Dormitory.GenderBlock.MALE,
            capacity=10,
        )
        self.programme = Programme.objects.create(
            name="WhatsApp Programme",
            code="WAP",
        )
        self.class_group = ClassGroup.objects.create(
            name="1A",
            programme=self.programme,
        )
        self.guardian = Guardian.objects.create(
            full_name="Consenting Guardian",
            phone_number="0240000000",
            alt_phone_number="0240000001",
            whatsapp_opt_in=True,
        )
        self.student = Student.objects.create(
            admission_no="WA-001",
            index_number="WA-I001",
            full_name="WhatsApp Student",
            gender=Student.Gender.MALE,
            programme=self.programme,
            class_group=self.class_group,
            house=self.house,
            dormitory=self.dormitory,
            guardian=self.guardian,
        )
        self.housemaster = HouseMaster.objects.create(
            full_name="WhatsApp Housemaster",
            staff_id="WA-HM-001",
            phone_number="0240000002",
            house=self.house,
        )
        self.exeat = Exeat.objects.create(
            student=self.student,
            exeat_type=Exeat.ExeatType.TOWN,
            reason="Family visit",
            destination="Accra",
            expected_departure=timezone.now(),
            expected_return=timezone.now() + timezone.timedelta(days=1),
            status=Exeat.Status.APPROVED,
            approved_by=self.housemaster,
        )
        WhatsAppConfiguration.objects.update_or_create(
            pk=1,
            defaults={"enabled": True},
        )

    def test_exeat_messages_require_consent_for_the_exact_primary_number(self):
        deliveries = enqueue_exeat_event_whatsapp(
            self.exeat,
            WhatsAppDelivery.EventType.APPROVED,
        )

        self.assertEqual(len(deliveries), 1)
        self.assertEqual(deliveries[0].phone_number, "+233240000000")
        self.assertEqual(deliveries[0].template_name, "school_exeat_update")
        self.assertEqual(
            deliveries[0].template_parameters[1],
            self.student.full_name,
        )
        self.assertNotEqual(
            deliveries[0].phone_number,
            "+233240000001",
            "An alternate number without its own consent must not be used.",
        )

    def test_group_notices_skip_guardians_without_whatsapp_consent(self):
        opted_out_guardian = Guardian.objects.create(
            full_name="Nonconsenting Guardian",
            phone_number="0240000003",
            whatsapp_opt_in=False,
        )
        Student.objects.create(
            admission_no="WA-002",
            index_number="WA-I002",
            full_name="Second WhatsApp Student",
            gender=Student.Gender.MALE,
            programme=self.programme,
            class_group=self.class_group,
            house=self.house,
            dormitory=self.dormitory,
            guardian=opted_out_guardian,
        )
        administrator = User.objects.create_user(
            username="wa-admin",
            password="test-password",
        )
        campaign = GroupSMSCampaign.objects.create(
            scope=GroupSMSCampaign.Scope.ALL_BOARDERS,
            message="School closes on Friday.",
            status=GroupSMSCampaign.Status.APPROVED,
            created_by=administrator,
        )

        deliveries = enqueue_group_campaign_whatsapp(campaign)

        self.assertEqual(len(deliveries), 1)
        self.assertEqual(deliveries[0].phone_number, "+233240000000")
        self.assertEqual(deliveries[0].template_name, "school_notice")

    @patch("core.services.whatsapp.send_whatsapp_template", return_value="wamid.sent")
    def test_delivery_task_stores_meta_acceptance_reference(self, _send_template):
        delivery = WhatsAppDelivery.objects.create(
            event_type=WhatsAppDelivery.EventType.APPROVED,
            phone_number="+233240000000",
            template_name="school_exeat_update",
            language_code="en_US",
            template_parameters=[],
            dedupe_key="task:accepted",
        )
        from core.tasks import send_whatsapp_delivery_task

        result = send_whatsapp_delivery_task.run(str(delivery.pk))

        delivery.refresh_from_db()
        self.assertTrue(result)
        self.assertEqual(delivery.status, WhatsAppDelivery.Status.SENT)
        self.assertEqual(delivery.provider_reference, "wamid.sent")
        self.assertEqual(delivery.attempts, 1)

    def test_student_form_records_guardian_consent_and_resets_it_on_number_change(self):
        administrator = User.objects.create_user(
            username="wa-student-admin",
            password="test-password",
        )
        guardian = Guardian.objects.create(
            full_name="Form Guardian",
            phone_number="+233240000010",
            whatsapp_opt_in=False,
        )
        student = Student.objects.create(
            admission_no="WA-FORM-001",
            index_number="WA-FORM-I001",
            full_name="Form Student",
            gender=Student.Gender.MALE,
            programme=self.programme,
            class_group=self.class_group,
            house=self.house,
            dormitory=self.dormitory,
            guardian=guardian,
            residency=Student.ResidencyStatus.BOARDING,
        )
        form_data = {
            "admission_no": student.admission_no,
            "index_number": student.index_number,
            "full_name": student.full_name,
            "gender": student.gender,
            "programme": self.programme.pk,
            "class_group": self.class_group.pk,
            "residency": Student.ResidencyStatus.BOARDING,
            "house": self.house.pk,
            "dormitory": self.dormitory.pk,
            "guardian_name": guardian.full_name,
            "guardian_phone": guardian.phone_number,
            "guardian_whatsapp_opt_in": "on",
        }
        form = StudentRegistrationForm(
            data=form_data,
            instance=student,
            actor=administrator,
        )
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        guardian.refresh_from_db()
        self.assertTrue(guardian.whatsapp_opt_in)
        self.assertEqual(guardian.whatsapp_consent_updated_by, administrator)

        changed_number_form = StudentRegistrationForm(
            data={**form_data, "guardian_phone": "+233240000011"},
            instance=student,
            actor=administrator,
        )
        self.assertTrue(changed_number_form.is_valid(), changed_number_form.errors)
        changed_student = changed_number_form.save()
        self.assertFalse(changed_student.guardian.whatsapp_opt_in)

    def test_staff_phone_change_clears_whatsapp_consent(self):
        administrator = User.objects.create_superuser(
            username="wa-staff-admin",
            email="admin@example.test",
            password="test-password",
        )
        staff_user = User.objects.create_user(
            username="wa-staff",
            password="test-password",
        )
        profile = staff_user.profile
        profile.phone_number = "+233240000020"
        profile.whatsapp_opt_in = True
        profile.save()
        request = RequestFactory().post("/configuration/save/staff/")
        request.user = administrator

        _save_staff_account(
            request,
            {
                "username": staff_user.username,
                "first_name": "",
                "last_name": "",
                "email": "",
                "phone_number": "+233240000021",
                "whatsapp_opt_in": True,
                "role": StaffRole.GATE_OFFICER,
                "house": None,
                "roll_call_dormitories": [],
                "password": "",
                "is_active": True,
            },
            user=staff_user,
        )

        profile.refresh_from_db()
        self.assertFalse(profile.whatsapp_opt_in)
        self.assertEqual(profile.whatsapp_consent_updated_by, administrator)

    def test_staff_creation_can_record_whatsapp_consent(self):
        administrator = User.objects.create_superuser(
            username="wa-staff-create-admin",
            email="create-admin@example.test",
            password="test-password",
        )
        request = RequestFactory().post("/configuration/save/staff/")
        request.user = administrator

        staff_user = _save_staff_account(
            request,
            {
                "username": "wa-consenting-staff",
                "first_name": "Staff",
                "last_name": "Member",
                "email": "",
                "phone_number": "+233240000022",
                "whatsapp_opt_in": True,
                "role": StaffRole.GATE_OFFICER,
                "house": None,
                "roll_call_dormitories": [],
                "password": "test-password",
                "is_active": True,
            },
        )

        staff_user.profile.refresh_from_db()
        self.assertTrue(staff_user.profile.whatsapp_opt_in)
        self.assertEqual(
            staff_user.profile.whatsapp_consent_updated_by,
            administrator,
        )

    def test_signed_webhook_updates_delivery_status(self):
        delivery = WhatsAppDelivery.objects.create(
            event_type=WhatsAppDelivery.EventType.APPROVED,
            phone_number="+233240000000",
            template_name="school_exeat_update",
            language_code="en_US",
            template_parameters=[],
            provider_reference="wamid.test-message",
            dedupe_key="webhook:test",
            status=WhatsAppDelivery.Status.SENT,
        )
        body = json.dumps(
            {
                "entry": [
                    {
                        "changes": [
                            {
                                "value": {
                                    "statuses": [
                                        {
                                            "id": delivery.provider_reference,
                                            "status": "delivered",
                                            "timestamp": str(int(timezone.now().timestamp())),
                                        }
                                    ]
                                }
                            }
                        ]
                    }
                ]
            }
        ).encode()
        signature = "sha256=" + hmac.new(
            b"test-app-secret",
            body,
            hashlib.sha256,
        ).hexdigest()

        response = Client().post(
            reverse("core:whatsapp_webhook"),
            data=body,
            content_type="application/json",
            HTTP_X_HUB_SIGNATURE_256=signature,
        )

        self.assertEqual(response.status_code, 200)
        delivery.refresh_from_db()
        self.assertEqual(delivery.status, WhatsAppDelivery.Status.DELIVERED)
        self.assertIsNotNone(delivery.delivered_at)

    def test_invalid_webhook_signature_is_rejected(self):
        response = Client().post(
            reverse("core:whatsapp_webhook"),
            data=b'{"entry":[]}',
            content_type="application/json",
            HTTP_X_HUB_SIGNATURE_256="sha256=invalid",
        )

        self.assertEqual(response.status_code, 403)

    def test_whatsapp_switch_is_independent_from_sms(self):
        administrator = User.objects.create_user(
            username="wa-config-admin",
            password="test-password",
        )
        UserProfile.objects.update_or_create(
            user=administrator,
            defaults={"role": StaffRole.ADMIN},
        )
        self.client.force_login(administrator)
        WhatsAppConfiguration.objects.update(enabled=False)
        SMSConfiguration.objects.update_or_create(
            pk=1,
            defaults={"enabled": False},
        )

        with override_settings(BACKGROUND_JOBS_ENABLED=True):
            response = self.client.post(
                reverse("core:set_whatsapp_enabled"),
                {"enabled": "true"},
            )

        self.assertEqual(response.status_code, 302)
        self.assertTrue(WhatsAppConfiguration.objects.get(pk=1).enabled)
        self.assertFalse(SMSConfiguration.is_enabled())


@override_settings(
    TENANCY_ENABLED=False,
    WHATSAPP_ACCESS_TOKEN="test-token",
    WHATSAPP_PHONE_NUMBER_ID="123456789",
    WHATSAPP_APP_SECRET="test-app-secret",
    WHATSAPP_VERIFY_TOKEN="test-verify-token",
    WHATSAPP_GRAPH_API_VERSION="v21.0",
    WHATSAPP_TEMPLATE_LANGUAGE="en_US",
)
class WhatsAppCloudAPITests(SimpleTestCase):
    @override_settings(TENANCY_ENABLED=True, WHATSAPP_TENANT_SCHEMA="pilot-school")
    @patch(
        "core.services.whatsapp.get_current_schema",
        return_value=SimpleNamespace(schema_name="other-school"),
    )
    def test_tenant_mode_rejects_non_pilot_schema(self, _get_schema):
        self.assertIn(
            "WhatsApp is restricted to the configured pilot school.",
            whatsapp_configuration_errors(),
        )

    @patch("core.services.whatsapp.requests.post")
    def test_sends_only_an_approved_template_payload(self, post):
        response = Mock()
        response.ok = True
        response.status_code = 200
        response.json.return_value = {"messages": [{"id": "wamid.accepted"}]}
        post.return_value = response
        delivery = WhatsAppDelivery(
            phone_number="+233240000000",
            template_name="school_notice",
            language_code="en_US",
            template_parameters=["Guardian", "Notice text"],
        )

        message_id = send_whatsapp_template(delivery)

        self.assertEqual(message_id, "wamid.accepted")
        self.assertEqual(
            post.call_args.kwargs["json"]["template"]["name"],
            "school_notice",
        )
        self.assertEqual(
            post.call_args.kwargs["json"]["template"]["components"][0]["parameters"],
            [
                {"type": "text", "text": "Guardian"},
                {"type": "text", "text": "Notice text"},
            ],
        )
