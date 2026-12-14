from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from simple_history.models import HistoricalRecords

from .constants import DEFAULT_THRESHOLDS


class ScoringSettings(models.Model):
    """Admin-configurable engine settings. Singleton row (pk=1)."""

    outstanding_min = models.PositiveSmallIntegerField(
        default=DEFAULT_THRESHOLDS["outstanding_min"], validators=[MinValueValidator(1), MaxValueValidator(100)]
    )
    very_good_min = models.PositiveSmallIntegerField(
        default=DEFAULT_THRESHOLDS["very_good_min"], validators=[MinValueValidator(1), MaxValueValidator(100)]
    )
    good_min = models.PositiveSmallIntegerField(
        default=DEFAULT_THRESHOLDS["good_min"], validators=[MinValueValidator(1), MaxValueValidator(100)]
    )
    average_min = models.PositiveSmallIntegerField(
        default=DEFAULT_THRESHOLDS["average_min"], validators=[MinValueValidator(1), MaxValueValidator(100)]
    )

    attendance_weight = models.PositiveSmallIntegerField(default=20)
    task_weight = models.PositiveSmallIntegerField(default=30)
    ticket_weight = models.PositiveSmallIntegerField(default=20)
    quiz_weight = models.PositiveSmallIntegerField(default=15)
    feedback_weight = models.PositiveSmallIntegerField(default=15)

    suggestion_enabled = models.BooleanField(default=True)
    target_resolution_hours = models.PositiveSmallIntegerField(default=48)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    history = HistoricalRecords()

    class Meta:
        verbose_name = "Scoring settings"
        verbose_name_plural = "Scoring settings"

    def __str__(self):
        return "Scoring settings"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    def clean(self):
        values = [self.outstanding_min, self.very_good_min, self.good_min, self.average_min]
        if values != sorted(values, reverse=True) or len(set(values)) != 4:
            raise ValidationError("Thresholds must be strictly descending: Outstanding > Very Good > Good > Average.")

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    @property
    def thresholds(self):
        return {
            "outstanding_min": self.outstanding_min,
            "very_good_min": self.very_good_min,
            "good_min": self.good_min,
            "average_min": self.average_min,
        }

    @property
    def source_weights(self):
        return {
            "attendance": self.attendance_weight,
            "tasks": self.task_weight,
            "tickets": self.ticket_weight,
            "quiz": self.quiz_weight,
            "feedback": self.feedback_weight,
        }


class AuditEvent(models.Model):
    """Workflow-level audit trail in addition to model history."""

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="audit_events"
    )
    action = models.CharField(max_length=60)
    target_type = models.CharField(max_length=60)
    target_id = models.CharField(max_length=40)
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.action} · {self.target_type}:{self.target_id}"
