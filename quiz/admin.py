from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import Question, Quiz, QuizAttempt


class QuestionInline(admin.TabularInline):
    model = Question
    extra = 1


@admin.register(Quiz)
class QuizAdmin(SimpleHistoryAdmin):
    list_display = ["title", "category", "question_count", "pass_percentage", "is_active"]
    list_filter = ["category", "is_active"]
    inlines = [QuestionInline]


@admin.register(Question)
class QuestionAdmin(SimpleHistoryAdmin):
    list_display = ["text", "quiz", "correct_index", "marks", "order"]
    list_filter = ["quiz"]


@admin.register(QuizAttempt)
class QuizAttemptAdmin(SimpleHistoryAdmin):
    list_display = ["staff", "quiz", "percentage", "passed", "submitted_at"]
    list_filter = ["quiz", "passed"]
    readonly_fields = ["answers", "score", "max_score", "percentage", "passed"]
