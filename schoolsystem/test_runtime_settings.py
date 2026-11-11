from unittest import TestCase

from schoolsystem.settings.runtime import select_settings


class RuntimeSettingsSelectionTests(TestCase):
    def test_explicit_settings_take_precedence(self):
        self.assertEqual(
            select_settings(
                {
                    "DJANGO_SETTINGS_MODULE": "schoolsystem.settings.test",
                    "RENDER": "true",
                    "PORT": "10000",
                }
            ),
            "schoolsystem.settings.test",
        )

    def test_render_selects_production(self):
        self.assertEqual(
            select_settings({"RENDER": "true", "PORT": "10000"}),
            "schoolsystem.settings.production",
        )

    def test_port_alone_does_not_select_production(self):
        self.assertEqual(
            select_settings({"PORT": "10000"}),
            "schoolsystem.settings.development",
        )
