import uuid
from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone
from simple_history.models import HistoricalRecords

FEEDBACK_QUESTIONS = [
    ("knowledge", "The staff member has the technical knowledge needed for this work."),
    ("helpfulness", "The staff member is approachable and helpful."),
    ("communication", "Communication is clear, timely and respectful."),
    ("reliability", "Commitments are met reliably and safely."),
]


def empty_scores():
    return {key: 0 for key, _ in FEEDBACK_QUESTIONS}


class FeedbackCampaign(models.Model):
    STUDENT = "STUDENT"
    COLLEAGUE = "COLLEAGUE"
    SUPERVISOR = "SUPERVISOR"
    AUDIENCE_CHOICES = [
        (STUDENT, "Students"),
        (COLLEAGUE, "Colleagues"),
        (SUPERVISOR, "Supervisors"),
    ]

    staff = models.ForeignKey("staff.StaffProfile", on_delete=models.CASCADE, related_name="feedback_campaigns")
    academic_year = models.ForeignKey("staff.AcademicYear", on_delete=models.CASCADE, related_name="feedback_campaigns")
    title = models.CharField(max_length=180)
    audience = models.CharField(max_length=12, choices=AUDIENCE_CHOICES, default=STUDENT)
    opens_at = models.DateField(default=timezone.localdate)
    closes_at = models.DateField()
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="feedback_campaigns"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    history = HistoricalRecords()

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.title} · {self.staff.user.full_name}"

    @property
    def is_open(self):
        today = timezone.localdate()
        return self.is_active and self.opens_at <= today <= self.closes_at

    @property
    def response_count(self):
        return self.responses.count()

    @property
    def average(self):
        agg = self.responses.aggregate(models.Avg("overall_score"))["overall_score__avg"]
        return round(Decimal(agg), 1) if agg is not None else None


class FeedbackToken(models.Model):
    """One-time, unlinked link token. It proves eligibility, not identity."""

    campaign = models.ForeignKey(FeedbackCampaign, on_delete=models.CASCADE, related_name="tokens")
    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    used_at = models.DateTimeField(null=True, blank=True)
    history = HistoricalRecords()

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"Token {str(self.token)[:8]}…"

    @property
    def is_valid(self):
        if self.used_at:
            return False
        if self.expires_at and self.expires_at < timezone.now():
            return False
        return True


class FeedbackResponse(models.Model):
    """Deliberately has no FK to FeedbackToken or User: responses stay anonymous."""

    campaign = models.ForeignKey(FeedbackCampaign, on_delete=models.CASCADE, related_name="responses")
    scores = models.JSONField(default=empty_scores)
    comment = models.TextField(blank=True)
    overall_score = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    submitted_at = models.DateTimeField(auto_now_add=True)
    history = HistoricalRecords()

    class Meta:
        ordering = ["-submitted_at"]

    def __str__(self):
        return f"{self.campaign.title} · {self.overall_score}/100"
