from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from accounts.models import RoleAssignment
from scoring.services import log_event
from staff.services import visible_staff

from .models import Question, Quiz, QuizAttempt


def _my_staff(request):
    return visible_staff(request.user).filter(user=request.user).first()


@login_required
def quiz_list(request):
    quizzes = Quiz.objects.filter(is_active=True).prefetch_related("questions")
    staff = _my_staff(request)
    attempts = (
        QuizAttempt.objects.filter(staff__in=visible_staff(request.user))
        .select_related("quiz", "staff__user")
        .order_by("-submitted_at")[:20]
    )
    best = {}
    if staff:
        for attempt in QuizAttempt.objects.filter(staff=staff).order_by("-percentage"):
            best.setdefault(attempt.quiz_id, attempt)
    context = {
        "quiz_rows": [{"quiz": quiz, "best": best.get(quiz.pk)} for quiz in quizzes],
        "attempts": attempts,
        "my_staff": staff,
        "best": best,
        "can_take": bool(staff),
        "role": request.user.primary_role,
    }
    return render(request, "quiz/list.html", context)


@login_required
def quiz_take(request, pk):
    quiz = get_object_or_404(Quiz.objects.prefetch_related("questions"), pk=pk, is_active=True)
    staff = _my_staff(request)
    if not staff:
        messages.info(request, "Quizzes are attempted by staff members. Officers can view results from staff profiles.")
        return redirect("quiz_list")
    questions = list(quiz.questions.all())
    if request.method == "POST":
        answers = {}
        for question in questions:
            value = request.POST.get(f"q_{question.pk}")
            if value is not None:
                answers[str(question.pk)] = value
        attempt = QuizAttempt(staff=staff, quiz=quiz, answers=answers, started_at=timezone.now())
        attempt.max_score = quiz.max_score
        attempt.grade()
        log_event(request.user, "quiz.submitted", attempt, {"percentage": str(attempt.percentage)})
        messages.success(request, f"Quiz submitted — {attempt.percentage}%.")
        return redirect("quiz_attempt", pk=attempt.pk)
    return render(
        request,
        "quiz/take.html",
        {"quiz": quiz, "questions": questions, "staff": staff, "active_department": staff.department.code},
    )


@login_required
def attempt_result(request, pk):
    attempt = get_object_or_404(
        QuizAttempt.objects.select_related("quiz", "staff__user"), pk=pk
    )
    visible_pks = set(visible_staff(request.user).values_list("id", flat=True))
    if attempt.staff_id not in visible_pks:
        raise PermissionDenied("You cannot view this attempt.")
    questions = list(attempt.quiz.questions.all())
    review = []
    for question in questions:
        selected = attempt.answers.get(str(question.pk))
        try:
            selected_index = int(selected) if selected is not None else None
        except (TypeError, ValueError):
            selected_index = None
        review.append(
            {
                "question": question,
                "selected": selected_index,
                "selected_text": question.options[selected_index]
                if selected_index is not None and 0 <= selected_index < len(question.options)
                else "Not answered",
                "correct_text": question.options[question.correct_index],
                "is_correct": selected_index == question.correct_index,
            }
        )
    return render(
        request,
        "quiz/result.html",
        {"attempt": attempt, "review": review, "active_department": attempt.staff.department.code},
    )
