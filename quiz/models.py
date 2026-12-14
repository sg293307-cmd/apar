from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone
from simple_history.models import HistoricalRecords


class Quiz(models.Model):
    TECHNICAL = "TECHNICAL"
    ADMIN = "ADMIN"
    CATEGORY_CHOICES = [(TECHNICAL, "Technical knowledge"), (ADMIN, "Administrative procedure")]

    title = models.CharField(max_length=180)
    category = models.CharField(max_length=12, choices=CATEGORY_CHOICES, default=TECHNICAL)
    description = models.TextField(blank=True)
    pass_percentage = models.PositiveSmallIntegerField(
        default=60, validators=[MinValueValidator(0), MaxValueValidator(100)]
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    history = HistoricalRecords()

    class Meta:
        ordering = ["category", "title"]
        verbose_name_plural = "quizzes"

    def __str__(self):
        return self.title

    @property
    def question_count(self):
        return self.questions.count()

    @property
    def max_score(self):
        return self.questions.aggregate(models.Sum("marks"))["marks__sum"] or 0


class Question(models.Model):
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="questions")
    text = models.CharField(max_length=400)
    options = models.JSONField(default=list, help_text="Four answer options.")
    correct_index = models.PositiveSmallIntegerField(default=0)
    marks = models.PositiveSmallIntegerField(default=1)
    explanation = models.TextField(blank=True)
    order = models.PositiveSmallIntegerField(default=0)
    history = HistoricalRecords()

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return self.text[:80]

    def clean(self):
        from django.core.exceptions import ValidationError

        if not isinstance(self.options, list) or len(self.options) < 2:
            raise ValidationError({"options": "Provide at least two options."})
        if self.correct_index >= len(self.options):
            raise ValidationError({"correct_index": "Correct option is out of range."})


class QuizAttempt(models.Model):
    staff = models.ForeignKey("staff.StaffProfile", on_delete=models.CASCADE, related_name="quiz_attempts")
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="attempts")
    answers = models.JSONField(default=dict, help_text="Question id → selected option index.")
    score = models.PositiveSmallIntegerField(default=0)
    max_score = models.PositiveSmallIntegerField(default=0)
    percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    passed = models.BooleanField(default=False)
    started_at = models.DateTimeField(default=timezone.now)
    submitted_at = models.DateTimeField(null=True, blank=True)
    history = HistoricalRecords()

    class Meta:
        ordering = ["-submitted_at", "-started_at"]

    def __str__(self):
        return f"{self.staff.user.full_name} · {self.quiz.title} · {self.percentage}%"

    def grade(self):
        questions = list(self.quiz.questions.all())
        score = 0
        max_score = 0
        for question in questions:
            max_score += question.marks
            selected = self.answers.get(str(question.pk))
            if selected is not None and int(selected) == question.correct_index:
                score += question.marks
        self.score = score
        self.max_score = max_score
        self.percentage = Decimal(round(score / max_score * 100, 2)) if max_score else Decimal("0")
        self.passed = self.percentage >= self.quiz.pass_percentage
        self.submitted_at = timezone.now()
        self.save()
        return self
