from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone
from simple_history.models import HistoricalRecords

from scoring.constants import BAND_SCORES, PART_B_ASSESSMENTS, Band


class AcademicYear(models.Model):
    name = models.CharField(max_length=16, unique=True, help_text="e.g. 2026-27")
    start_date = models.DateField()
    end_date = models.DateField()
    review_deadline = models.DateField(help_text="Last date for Reviewing Officers to finalise APARs.")
    is_active = models.BooleanField(default=False)
    history = HistoricalRecords()

    class Meta:
        ordering = ["-start_date"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if self.is_active:
            AcademicYear.objects.exclude(pk=self.pk).update(is_active=False)
        super().save(*args, **kwargs)

    @classmethod
    def current(cls):
        today = timezone.localdate()
        return cls.objects.filter(start_date__lte=today, end_date__gte=today).first() or cls.objects.first()


class Parameter(models.Model):
    TECHNICAL = "TECHNICAL"
    ADMIN = "ADMIN"
    CONDUCT = "CONDUCT"
    CATEGORY_CHOICES = [
        (TECHNICAL, "Technical"),
        (ADMIN, "Administrative"),
        (CONDUCT, "Conduct & collaboration"),
    ]

    code = models.SlugField(max_length=48, unique=True)
    name = models.CharField(max_length=160)
    short_name = models.CharField(max_length=60, blank=True)
    category = models.CharField(max_length=12, choices=CATEGORY_CHOICES, default=TECHNICAL)
    description = models.TextField(blank=True)
    weight = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("1.00"),
        validators=[MinValueValidator(Decimal("0.25")), MaxValueValidator(Decimal("5.00"))],
        help_text="Relative weight used for the weighted overall grade.",
    )
    order = models.PositiveSmallIntegerField(default=0)
    evidence_sources = models.JSONField(
        default=list,
        blank=True,
        help_text="Keys of evidence modules used to build a suggestion.",
    )
    is_active = models.BooleanField(default=True)
    history = HistoricalRecords()

    class Meta:
        ordering = ["order", "name"]

    def __str__(self):
        return self.name

    @property
    def display_short(self):
        return self.short_name or self.name


class StaffProfile(models.Model):
    PERMANENT = "PERMANENT"
    CONTRACT = "CONTRACT"
    DEPUTATION = "DEPUTATION"
    EMPLOYMENT_CHOICES = [
        (PERMANENT, "Permanent"),
        (CONTRACT, "Contract"),
        (DEPUTATION, "Deputation"),
    ]

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="staff_profile")
    employee_code = models.CharField(max_length=20, unique=True)
    department = models.ForeignKey("accounts.Department", on_delete=models.PROTECT, related_name="staff")
    lab_name = models.CharField(max_length=120, blank=True)
    father_name = models.CharField(max_length=120)
    date_of_birth = models.DateField()
    designation = models.CharField(max_length=120)
    employment_type = models.CharField(max_length=12, choices=EMPLOYMENT_CHOICES, default=PERMANENT)
    pay_level = models.CharField(
        max_length=120,
        default="Level 6 (₹35,400 – ₹1,12,400)",
        help_text="7th CPC pay level and pay matrix range.",
    )
    date_of_joining = models.DateField(help_text="Date of joining the Institute.")
    current_post_since = models.DateField(help_text="Date of joining the present post.")
    highest_qualification = models.CharField(max_length=160, blank=True)
    office_phone = models.CharField(max_length=20, blank=True)
    office_location = models.CharField(max_length=160, blank=True)
    reporting_officer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="staff_reporting",
    )
    reviewing_officer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="staff_reviewing",
    )
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)
    history = HistoricalRecords()

    class Meta:
        ordering = ["user__first_name", "user__last_name"]
        verbose_name = "Staff profile"

    def __str__(self):
        return f"{self.user.full_name} ({self.employee_code})"

    def get_absolute_url(self):
        return reverse("staff_detail", args=[self.pk])

    @property
    def age(self):
        today = timezone.localdate()
        return today.year - self.date_of_birth.year - (
            (today.month, today.day) < (self.date_of_birth.month, self.date_of_birth.day)
        )

    @property
    def service_years(self):
        today = timezone.localdate()
        years = today.year - self.date_of_joining.year
        if (today.month, today.day) < (self.date_of_joining.month, self.date_of_joining.day):
            years -= 1
        months = (today.month - self.date_of_joining.month) % 12
        return f"{years} years {months} months"

    def apar_for(self, academic_year):
        return self.apars.filter(academic_year=academic_year).first()


class APAR(models.Model):
    DRAFT = "DRAFT"
    REPORTING = "REPORTING"
    REVIEWING = "REVIEWING"
    FINALIZED = "FINALIZED"
    STATUS_CHOICES = [
        (DRAFT, "Draft"),
        (REPORTING, "With Reporting Officer"),
        (REVIEWING, "With Reviewing Officer"),
        (FINALIZED, "Finalized"),
    ]
    STATUS_TONES = {
        DRAFT: "status-red",
        REPORTING: "status-amber",
        REVIEWING: "status-purple",
        FINALIZED: "status-green",
    }

    staff = models.ForeignKey(StaffProfile, on_delete=models.CASCADE, related_name="apars")
    academic_year = models.ForeignKey(AcademicYear, on_delete=models.PROTECT, related_name="apars")
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=DRAFT)
    reporting_officer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="apars_reporting",
    )
    reviewing_officer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="apars_reviewing",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="apars_created",
    )

    # Part B — Reviewing Officer
    length_of_service = models.CharField(max_length=120, blank=True)
    part_b_assessment = models.CharField(max_length=20, choices=PART_B_ASSESSMENTS, blank=True)
    communicable_remarks = models.TextField(blank=True)
    development_suggestions = models.TextField(blank=True)
    other_comments = models.TextField(blank=True)

    overall_score = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    suggested_overall_band = models.CharField(max_length=20, choices=Band.choices, blank=True)
    final_overall_band = models.CharField(max_length=20, choices=Band.choices, blank=True)

    submitted_at = models.DateTimeField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    finalized_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    history = HistoricalRecords()

    class Meta:
        ordering = ["staff__user__first_name"]
        constraints = [
            models.UniqueConstraint(fields=["staff", "academic_year"], name="uniq_apar_staff_year")
        ]

    def __str__(self):
        return f"APAR {self.academic_year} — {self.staff.user.full_name}"

    def get_absolute_url(self):
        return reverse("report_preview", args=[self.pk])

    @property
    def is_locked(self):
        return self.status == self.FINALIZED

    @property
    def status_tone(self):
        return self.STATUS_TONES.get(self.status, "status-amber")

    @property
    def is_part_a_complete(self):
        return self.ratings.filter(final_band__gt="").count() == 12

    @property
    def rated_count(self):
        return self.ratings.exclude(final_band="").count()

    @property
    def progress_percent(self):
        return round(self.rated_count / 12 * 100)

    def recalculate_overall(self):
        from scoring.constants import band_for_score
        from scoring.services import thresholds, weighted_overall

        score = weighted_overall(self)
        self.overall_score = score
        self.suggested_overall_band = band_for_score(score, thresholds())
        self.save(update_fields=["overall_score", "suggested_overall_band", "updated_at"])
        return score

    def can_edit_part_a(self, user):
        return (
            not self.is_locked
            and self.status in {self.DRAFT, self.REPORTING}
            and (user.is_admin or user == self.reporting_officer)
        )

    def can_edit_part_b(self, user):
        return (
            not self.is_locked
            and self.status == self.REVIEWING
            and (user.is_admin or user == self.reviewing_officer)
        )

    def can_view_full(self, user):
        if user.is_admin or user == self.reporting_officer or user == self.reviewing_officer:
            return True
        return self.staff.user_id == user.id and self.status == self.FINALIZED

    def can_view_remarks(self, user):
        return self.staff.user_id == user.id and self.status == self.FINALIZED


class Rating(models.Model):
    apar = models.ForeignKey(APAR, on_delete=models.CASCADE, related_name="ratings")
    parameter = models.ForeignKey(Parameter, on_delete=models.PROTECT, related_name="ratings")
    evidence_score = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    suggested_band = models.CharField(max_length=20, choices=Band.choices, blank=True)
    suggested_score = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    evidence_snapshot = models.JSONField(default=dict, blank=True)
    evidence_note = models.TextField(blank=True)
    final_band = models.CharField(max_length=20, choices=Band.choices, blank=True)
    comment = models.TextField(blank=True, help_text="Mandatory when overriding the suggestion.")
    is_overridden = models.BooleanField(default=False)
    officer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="ratings_given",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    history = HistoricalRecords()

    class Meta:
        ordering = ["parameter__order"]
        constraints = [
            models.UniqueConstraint(fields=["apar", "parameter"], name="uniq_rating_apar_parameter")
        ]

    def __str__(self):
        return f"{self.parameter.display_short}: {self.get_final_band_display() or 'Not rated'}"

    @property
    def is_rated(self):
        return bool(self.final_band)

    @property
    def final_display(self):
        return dict(Band.choices).get(self.final_band, "Not rated")

    @property
    def suggested_display(self):
        return dict(Band.choices).get(self.suggested_band, "—")

    @property
    def final_score_value(self):
        return BAND_SCORES.get(self.final_band)

    @property
    def weight(self):
        return self.parameter.weight

    def save(self, *args, **kwargs):
        if self.final_band and self.suggested_band:
            self.is_overridden = self.final_band != self.suggested_band
        else:
            self.is_overridden = False
        super().save(*args, **kwargs)

    def record_override(self, officer, reason):
        previous = (
            RatingOverrideLog.objects.filter(rating=self)
            .order_by("-created_at")
            .values_list("new_band", flat=True)
            .first()
            or self.suggested_band
        )
        if self.final_band and self.final_band != previous:
            RatingOverrideLog.objects.create(
                rating=self,
                apar=self.apar,
                parameter=self.parameter,
                officer=officer,
                old_band=previous,
                new_band=self.final_band,
                reason=reason,
            )


class RatingOverrideLog(models.Model):
    """Immutable audit of every officer override (who, when, old, new, why)."""

    rating = models.ForeignKey(Rating, on_delete=models.CASCADE, related_name="override_logs")
    apar = models.ForeignKey(APAR, on_delete=models.CASCADE, related_name="override_logs")
    parameter = models.ForeignKey(Parameter, on_delete=models.PROTECT, related_name="override_logs")
    officer = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="overrides"
    )
    old_band = models.CharField(max_length=20, choices=Band.choices, blank=True)
    new_band = models.CharField(max_length=20, choices=Band.choices, blank=True)
    reason = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.get_parameter_display()} · {self.old_band} → {self.new_band}"
