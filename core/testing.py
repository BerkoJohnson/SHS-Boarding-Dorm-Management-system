"""Test helpers for building valid operational data.

These helpers live outside the ``test*.py`` discovery pattern so they can be
imported by both unit tests and API tests without being collected themselves.
"""

from datetime import timedelta

from django.utils import timezone

from core.models import AcademicTerm, AcademicYear


def create_active_calendar(
    *,
    start_date=None,
    end_date=None,
    term=None,
    level=None,
):
    """Create and activate a year/term pair for operational record tests."""

    start_date = start_date or timezone.localdate()
    end_date = end_date or (start_date + timedelta(days=300))
    academic_year = AcademicYear.objects.create(
        start_date=start_date,
        end_date=end_date,
        is_current=True,
    )
    academic_term = AcademicTerm.objects.create(
        academic_year=academic_year,
        term=term or AcademicTerm.TermChoice.TERM_1,
        level=level or AcademicTerm.LevelChoice.ALL,
        start_date=start_date,
        end_date=min(end_date, start_date + timedelta(days=90)),
        is_current=True,
    )
    return academic_year, academic_term
