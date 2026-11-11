"""Select default settings without inferring production from a bound port."""

import os


def select_settings(environ=None):
    environ = os.environ if environ is None else environ
    configured = environ.get("DJANGO_SETTINGS_MODULE", "").strip()
    if configured:
        return configured
    if environ.get("RENDER", "").strip().lower() == "true":
        return "schoolsystem.settings.production"
    return "schoolsystem.settings.development"
