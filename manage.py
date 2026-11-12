#!/usr/bin/env python
"""Django's command-line utility for administrative tasks."""
import os
import sys


def main():
    """Run administrative tasks."""
    from schoolsystem.settings.runtime import select_settings

    arguments = sys.argv[1:]
    command_index = 0
    while command_index < len(arguments):
        argument = arguments[command_index]
        if argument in {"--settings", "--pythonpath", "--verbosity", "-v"}:
            command_index += 2
        elif argument.startswith("-"):
            command_index += 1
        else:
            break
    is_migrate_neon = (
        command_index < len(arguments)
        and arguments[command_index] == "migrate_neon"
    )
    has_settings_option = any(
        argument == "--settings" or argument.startswith("--settings=")
        for argument in arguments
    )
    if is_migrate_neon:
        # A database migration does not dispatch background tasks or need a broker.
        os.environ["BACKGROUND_JOBS_ENABLED"] = "false"
        if not has_settings_option:
            os.environ["DJANGO_SETTINGS_MODULE"] = (
                "schoolsystem.settings.production"
            )
    else:
        os.environ.setdefault("DJANGO_SETTINGS_MODULE", select_settings())
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Couldn't import Django. Are you sure it's installed and "
            "available on your PYTHONPATH environment variable? Did you "
            "forget to activate a virtual environment?"
        ) from exc
    execute_from_command_line(sys.argv)


if       __name__ == '__main__':
    main()
