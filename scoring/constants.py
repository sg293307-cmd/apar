"""Shared vocabulary for APAR ratings. The form uses words, never ticks."""

from django.db import models


class Band(models.TextChoices):
    OUTSTANDING = "OUTSTANDING", "Outstanding"
    VERY_GOOD = "VERY_GOOD", "Very Good"
    GOOD = "GOOD", "Good"
    AVERAGE = "AVERAGE", "Average"
    POOR = "POOR", "Poor"


# A representative 0–100 score for each word. Suggestion thresholds decide the
# word; this mapping lets an overridden word contribute to the weighted grade.
BAND_SCORES = {
    Band.OUTSTANDING: 95,
    Band.VERY_GOOD: 82,
    Band.GOOD: 67,
    Band.AVERAGE: 49,
    Band.POOR: 25,
}

BAND_SHORT = {
    Band.OUTSTANDING: "Outstanding",
    Band.VERY_GOOD: "Very Good",
    Band.GOOD: "Good",
    Band.AVERAGE: "Average",
    Band.POOR: "Poor",
}

# Reviewing Officer Part B vocabulary differs from Part A by design.
PART_B_ASSESSMENTS = [
    ("OUTSTANDING", "Outstanding"),
    ("VERY_GOOD", "Very Good"),
    ("GOOD", "Good"),
    ("SATISFACTORY", "Satisfactory"),
    ("UNSATISFACTORY", "Unsatisfactory"),
]

DEFAULT_THRESHOLDS = {
    "outstanding_min": 90,
    "very_good_min": 75,
    "good_min": 60,
    "average_min": 40,
}


def band_for_score(score, thresholds=None):
    """Map a 0–100 score to an APAR word using admin-configured cut-offs."""
    thresholds = thresholds or DEFAULT_THRESHOLDS
    score = max(0, min(100, round(float(score))))
    if score >= thresholds["outstanding_min"]:
        return Band.OUTSTANDING
    if score >= thresholds["very_good_min"]:
        return Band.VERY_GOOD
    if score >= thresholds["good_min"]:
        return Band.GOOD
    if score >= thresholds["average_min"]:
        return Band.AVERAGE
    return Band.POOR


def score_for_band(band):
    return BAND_SCORES.get(band, 0)
