"""Unit tests for the evidence → score → band → weighted overall pipeline."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from scoring.constants import DEFAULT_THRESHOLDS, Band, band_for_score
from scoring.services import attendance_metrics, weighted_overall
from staff.models import Rating
from tasks.models import AttendanceRecord


@pytest.mark.parametrize(
    ("score", "expected"),
    [
        (100, Band.OUTSTANDING),
        (90, Band.OUTSTANDING),
        (89, Band.VERY_GOOD),
        (75, Band.VERY_GOOD),
        (74, Band.GOOD),
        (60, Band.GOOD),
        (59, Band.AVERAGE),
        (40, Band.AVERAGE),
        (39, Band.POOR),
        (0, Band.POOR),
    ],
)
def test_band_boundaries_use_configured_thresholds(score, expected):
    assert band_for_score(score, DEFAULT_THRESHOLDS) == expected


def test_band_for_score_clamps_out_of_range_values():
    assert band_for_score(-10, DEFAULT_THRESHOLDS) == Band.POOR
    assert band_for_score(140, DEFAULT_THRESHOLDS) == Band.OUTSTANDING


def test_band_for_score_respects_custom_thresholds():
    thresholds = {
        "outstanding_min": 80,
        "very_good_min": 65,
        "good_min": 50,
        "average_min": 30,
    }
    assert band_for_score(80, thresholds) == Band.OUTSTANDING
    assert band_for_score(64, thresholds) == Band.GOOD


@pytest.mark.django_db
def test_attendance_score_applies_late_penalty(apar):
    staff = apar.staff
    start = apar.academic_year.start_date
    for index in range(18):
        AttendanceRecord.objects.create(staff=staff, date=start + timedelta(days=index), status=AttendanceRecord.PRESENT)
    AttendanceRecord.objects.create(staff=staff, date=start + timedelta(days=20), status=AttendanceRecord.LATE, minutes_late=25)
    AttendanceRecord.objects.create(staff=staff, date=start + timedelta(days=21), status=AttendanceRecord.ABSENT)

    result = attendance_metrics(staff, apar)

    # (18 present + 1 late) / 20 days = 95%, minus 1.5 for the late mark.
    assert result["available"] is True
    assert result["score"] == pytest.approx(93.5, abs=0.01)
    assert result["metrics"]["total"] == 20
    assert result["metrics"]["attendance_rate"] == pytest.approx(95.0, abs=0.01)


@pytest.mark.django_db
def test_attendance_has_no_score_without_records(apar):
    result = attendance_metrics(apar.staff, apar)
    assert result["available"] is False
    assert result["score"] is None


@pytest.mark.django_db
def test_weighted_overall_uses_officer_words_not_suggestions(apar, parameters):
    technical, punctuality = parameters
    Rating.objects.create(
        apar=apar,
        parameter=technical,
        final_band=Band.OUTSTANDING,
        suggested_band=Band.POOR,
    )
    Rating.objects.create(
        apar=apar,
        parameter=punctuality,
        final_band=Band.POOR,
        suggested_band=Band.OUTSTANDING,
    )

    # (95 × 1.5 + 25 × 1.0) / 2.5 = 67.0 — the officer's words, not the evidence.
    assert weighted_overall(apar) == Decimal("67.00")


@pytest.mark.django_db
def test_weighted_overall_is_zero_without_ratings(apar, parameters):
    assert weighted_overall(apar) == Decimal("0.00")
