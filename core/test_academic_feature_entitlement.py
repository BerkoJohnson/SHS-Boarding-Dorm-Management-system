from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.contrib.messages import get_messages
from django.contrib.messages.storage.fallback import FallbackStorage
from django.core.exceptions import PermissionDenied
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from core.models import StaffRole, UserProfile
from core.permissions import (
    can_access_teaching_workspace,
    can_manage_timetable,
    can_submit_classroom_conduct,
    get_available_workspaces,
    is_form_master_user,
    is_hod_user,
    is_subject_teacher_user,
)
from core.views import StaffLoginView, dashboard_view
from tenancy.entitlements import feature_enabled
from tenancy.feature_defaults import PLAN_DEFAULTS
from tenancy.management.commands.tenant_features import BOOLEAN_FEATURES

User = get_user_model()


class AcademicFeatureEntitlementTests(SimpleTestCase):
    """Test plan defaults and entitlement toggle resolution for academic_features."""

    def test_boolean_features_contains_academic_features(self):
        self.assertIn("academic_features", BOOLEAN_FEATURES)
        self.assertIn("timetable", BOOLEAN_FEATURES["academic_features"].lower())

    def test_plan_defaults_registration(self):
        self.assertFalse(PLAN_DEFAULTS["free"]["academic_features"])
        self.assertFalse(PLAN_DEFAULTS["starter"]["academic_features"])
        self.assertTrue(PLAN_DEFAULTS["standard"]["academic_features"])
        self.assertTrue(PLAN_DEFAULTS["premium"]["academic_features"])
        self.assertTrue(PLAN_DEFAULTS["pilot"]["academic_features"])
        self.assertTrue(PLAN_DEFAULTS["enterprise"]["academic_features"])

    @override_settings(TENANCY_ENABLED=True)
    @patch("tenancy.entitlements._current_schema_name", return_value="school")
    @patch(
        "tenancy.entitlements._subscription",
        return_value=SimpleNamespace(features={}, plan_tier="standard"),
    )
    def test_standard_plan_enables_academic_features_by_default(self, _sub, _schema):
        self.assertTrue(feature_enabled("academic_features"))

    @override_settings(TENANCY_ENABLED=True)
    @patch("tenancy.entitlements._current_schema_name", return_value="school")
    @patch(
        "tenancy.entitlements._subscription",
        return_value=SimpleNamespace(
            features={"academic_features": False},
            plan_tier="standard",
        ),
    )
    def test_explicit_tenant_override_disables_academic_features(self, _sub, _schema):
        self.assertFalse(feature_enabled("academic_features"))


class AcademicPermissionsAndWorkspacesTests(SimpleTestCase):
    """Test that permissions and workspace generation gate on academic_features."""

    def setUp(self):
        self.factory = RequestFactory()

    @patch("core.permissions.feature_enabled", return_value=False)
    def test_permissions_return_false_when_feature_disabled(self, mock_feature):
        user = MagicMock()
        user.is_authenticated = True
        user.is_active = True
        user.is_superuser = False

        profile = MagicMock()
        profile.role = StaffRole.ACADEMIC_HEAD
        profile.can_oversee_teaching_learning = True
        profile.is_teaching_staff = True
        profile.is_hod = True
        profile.is_form_master = True

        with patch("core.permissions.get_user_profile", return_value=profile):
            self.assertFalse(can_manage_timetable(user))
            self.assertFalse(can_access_teaching_workspace(user))
            self.assertFalse(is_hod_user(user))
            self.assertFalse(is_form_master_user(user))
            self.assertFalse(is_subject_teacher_user(user))
            self.assertFalse(can_submit_classroom_conduct(user))

    @patch("core.permissions.feature_enabled", return_value=False)
    def test_get_available_workspaces_omits_academic_workspaces_when_disabled(self, mock_feature):
        user = MagicMock()
        user.is_authenticated = True
        user.is_superuser = False
        user.housemaster = None

        # Staff with Academic Head role only
        profile_acad = MagicMock()
        profile_acad.role = StaffRole.ACADEMIC_HEAD
        profile_acad.is_academic_head = True
        profile_acad.is_hod = False
        profile_acad.is_form_master = False
        profile_acad.is_teaching_staff = False
        profile_acad.has_role = lambda *roles: False

        with patch("core.permissions.get_user_profile", return_value=profile_acad):
            workspaces = get_available_workspaces(user)
            self.assertEqual(workspaces, [])

        # Dual-hat staff: Housemaster who is also a Teacher
        profile_dual = MagicMock()
        profile_dual.role = StaffRole.HOUSEMASTER
        profile_dual.is_academic_head = False
        profile_dual.is_hod = False
        profile_dual.is_form_master = False
        profile_dual.is_teaching_staff = True
        profile_dual.has_role = lambda *roles: StaffRole.HOUSEMASTER in roles

        with patch("core.permissions.get_user_profile", return_value=profile_dual):
            workspaces = get_available_workspaces(user)
            keys = [w["key"] for w in workspaces]
            self.assertIn("boarding", keys)
            self.assertNotIn("teaching", keys)


class AcademicLoginAndDashboardViewTests(SimpleTestCase):
    """Test login warning notifications and dashboard routing when academic features are disabled."""

    def setUp(self):
        self.factory = RequestFactory()

    @patch("core.views.feature_enabled", return_value=False)
    def test_login_warning_dispatched_for_academic_roles(self, mock_feature):
        request = self.factory.post("/login/")
        request.session = {}
        messages_storage = FallbackStorage(request)
        setattr(request, "_messages", messages_storage)

        teacher_user = MagicMock()
        teacher_user.is_authenticated = True
        teacher_user.is_superuser = False

        profile = MagicMock()
        profile.role = StaffRole.TEACHER
        profile.is_teacher = True

        view = StaffLoginView()
        view.request = request

        with patch("core.views.get_user_profile", return_value=profile):
            form = MagicMock()
            request.user = teacher_user
            with patch("django.contrib.auth.views.LoginView.form_valid") as mock_super_form_valid:
                mock_super_form_valid.return_value = MagicMock(status_code=302)
                view.form_valid(form)

        dispatched = [str(m.message) for m in get_messages(request)]
        self.assertTrue(any("Academic and timetable features are currently disabled" in m for m in dispatched))

    @patch("core.views.feature_enabled", return_value=False)
    def test_login_warning_not_dispatched_for_non_academic_roles(self, mock_feature):
        request = self.factory.post("/login/")
        request.session = {}
        messages_storage = FallbackStorage(request)
        setattr(request, "_messages", messages_storage)

        gate_user = MagicMock()
        gate_user.is_authenticated = True
        gate_user.is_superuser = False

        profile = MagicMock()
        profile.role = StaffRole.GATE_OFFICER
        profile.is_teacher = False

        view = StaffLoginView()
        view.request = request

        with patch("core.views.get_user_profile", return_value=profile):
            form = MagicMock()
            request.user = gate_user
            with patch("django.contrib.auth.views.LoginView.form_valid") as mock_super_form_valid:
                mock_super_form_valid.return_value = MagicMock(status_code=302)
                view.form_valid(form)

        dispatched = [str(m.message) for m in get_messages(request)]
        self.assertFalse(any("Academic and timetable features" in m for m in dispatched))

    @patch("core.views.feature_enabled")
    def test_dashboard_renders_access_pending_for_pure_academic_when_disabled(self, mock_feature):
        mock_feature.side_effect = lambda key: False if key == "academic_features" else True

        request = self.factory.get("/")
        request.session = {}
        request.user = MagicMock()
        request.user.is_authenticated = True
        request.user.is_superuser = False

        profile = MagicMock()
        profile.role = StaffRole.ACADEMIC_HEAD
        profile.is_academic_head = True
        profile.roll_call_dormitories.exists.return_value = False
        profile.has_role = lambda *roles: False
        setattr(request.user, "housemaster", None)

        with patch("core.views.get_user_profile", return_value=profile), \
             patch("core.views.get_available_workspaces", return_value=[]), \
             patch("core.views.render") as mock_render:
            dashboard_view(request)
            mock_render.assert_called_once()
            args, kwargs = mock_render.call_args
            self.assertEqual(args[1], "core/access_pending.html")
            context = args[2]
            self.assertIn("Academic and timetable features are currently disabled", context.get("pending_reason", ""))


class AcademicViewsEndpointAccessTests(SimpleTestCase):
    """Test that all Timetable and Teaching views raise PermissionDenied when disabled."""

    def setUp(self):
        self.factory = RequestFactory()

    @patch("tenancy.entitlements.feature_enabled", return_value=False)
    def test_timetable_dashboard_view_denied_when_disabled(self, mock_feature):
        from core.timetable_views import timetable_dashboard_view

        request = self.factory.get("/timetable/")
        request.user = MagicMock()
        request.user.is_authenticated = True
        request.user.is_superuser = True

        with self.assertRaises(PermissionDenied):
            timetable_dashboard_view(request)

    @patch("tenancy.entitlements.feature_enabled", return_value=False)
    def test_curriculum_setup_view_denied_when_disabled(self, mock_feature):
        from core.timetable_views import curriculum_setup_view

        request = self.factory.get("/timetable/curriculum/")
        request.user = MagicMock()
        request.user.is_authenticated = True
        request.user.is_superuser = True

        with self.assertRaises(PermissionDenied):
            curriculum_setup_view(request)

    @patch("tenancy.entitlements.feature_enabled", return_value=False)
    def test_teaching_hub_view_denied_when_disabled(self, mock_feature):
        from core.teacher_views import teaching_hub_view

        request = self.factory.get("/teaching/")
        request.user = MagicMock()
        request.user.is_authenticated = True
        request.user.is_superuser = True

        with self.assertRaises(PermissionDenied):
            teaching_hub_view(request)

    @patch("tenancy.entitlements.feature_enabled", return_value=False)
    def test_academic_head_dashboard_view_denied_when_disabled(self, mock_feature):
        from core.teacher_views import academic_head_dashboard_view

        request = self.factory.get("/teaching/academic-head/")
        request.user = MagicMock()
        request.user.is_authenticated = True
        request.user.is_superuser = True

        with self.assertRaises(PermissionDenied):
            academic_head_dashboard_view(request)

    @patch("tenancy.entitlements.feature_enabled", return_value=False)
    def test_hod_dashboard_view_denied_when_disabled(self, mock_feature):
        from core.teacher_views import hod_dashboard_view

        request = self.factory.get("/teaching/hod/")
        request.user = MagicMock()
        request.user.is_authenticated = True
        request.user.is_superuser = True

        with self.assertRaises(PermissionDenied):
            hod_dashboard_view(request)

    @patch("tenancy.entitlements.feature_enabled", return_value=False)
    def test_form_master_dashboard_view_denied_when_disabled(self, mock_feature):
        from core.teacher_views import form_master_dashboard_view

        request = self.factory.get("/academics/form-master/")
        request.user = MagicMock()
        request.user.is_authenticated = True
        request.user.is_superuser = True

        with self.assertRaises(PermissionDenied):
            form_master_dashboard_view(request)
