"""Smoke tests for evidence ingestion, quizzes, PDF output and demo sign-in."""

from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from quiz.models import Question, Quiz, QuizAttempt
from tasks.models import AttendanceRecord


@pytest.mark.django_db
def test_attendance_csv_import_creates_and_updates_rows(client, officer, staff_profile, year):
    client.force_login(officer)
    payload = (
        "date,status,minutes_late,remarks\n"
        "2026-04-06,LATE,12,Signal delay\n"
        "2026-04-07,PRESENT,0,\n"
    )
    upload = SimpleUploadedFile("attendance.csv", payload.encode(), content_type="text/csv")

    response = client.post(
        reverse("attendance_import"),
        {"staff": staff_profile.pk, "csv_file": upload},
    )

    assert response.status_code == 302
    assert AttendanceRecord.objects.filter(staff=staff_profile).count() == 2
    late = AttendanceRecord.objects.get(staff=staff_profile, date="2026-04-06")
    assert late.status == AttendanceRecord.LATE
    assert late.minutes_late == 12

    # Re-importing the same dates updates instead of duplicating.
    upload = SimpleUploadedFile(
        "attendance.csv",
        b"date,status,minutes_late,remarks\n2026-04-06,PRESENT,0,Regularised\n",
        content_type="text/csv",
    )
    client.post(reverse("attendance_import"), {"staff": staff_profile.pk, "csv_file": upload})
    assert AttendanceRecord.objects.filter(staff=staff_profile).count() == 2
    late.refresh_from_db()
    assert late.status == AttendanceRecord.PRESENT


@pytest.mark.django_db
def test_quiz_submission_is_graded_and_stored(client, staff_user, staff_profile):
    quiz = Quiz.objects.create(title="Workplace safety", category=Quiz.TECHNICAL)
    q1 = Question.objects.create(
        quiz=quiz, text="Wear PPE?", options=["No", "Yes"], correct_index=1, marks=2, order=1
    )
    q2 = Question.objects.create(
        quiz=quiz, text="Report faults?", options=["Yes", "No"], correct_index=0, marks=2, order=2
    )
    client.force_login(staff_user)

    response = client.post(
        reverse("quiz_take", args=[quiz.pk]),
        {f"q_{q1.pk}": "1", f"q_{q2.pk}": "1"},
    )

    assert response.status_code == 302
    attempt = QuizAttempt.objects.get(staff=staff_profile, quiz=quiz)
    assert attempt.score == 2
    assert attempt.max_score == 4
    assert attempt.percentage == 50
    assert attempt.submitted_at is not None
    result = client.get(reverse("quiz_attempt", args=[attempt.pk]))
    assert result.status_code == 200
    assert b"50" in result.content


@pytest.mark.django_db
def test_report_pdf_is_downloadable(client, officer, apar):
    client.force_login(officer)

    response = client.get(reverse("report_pdf", args=[apar.pk]))

    assert response.status_code == 200
    assert response["Content-Type"] == "application/pdf"
    assert response.content.startswith(b"%PDF")
    assert len(response.content) > 5_000


@pytest.mark.django_db
def test_demo_login_can_be_disabled(client, settings, staff_user):
    settings.ALLOW_DEMO_LOGIN = False
    response = client.post(reverse("demo_login"), {"email": staff_user.email})
    assert response.status_code == 302
    assert response.url == reverse("account_login")
    assert "_auth_user_id" not in client.session


@pytest.mark.django_db
def test_demo_login_signs_in_a_seeded_style_account(client, settings, staff_user):
    settings.ALLOW_DEMO_LOGIN = True
    response = client.post(reverse("demo_login"), {"email": staff_user.email})
    assert response.status_code == 302
    assert response.url == reverse("home")
    assert client.session["_auth_user_id"] == str(staff_user.pk)


@pytest.mark.django_db
def test_staff_dashboard_has_a_populated_evidence_snapshot(client, staff_user, staff_profile, apar):
    client.force_login(staff_user)

    response = client.get(reverse("home"))

    assert response.status_code == 200
    assert set(response.context["evidence_snapshot"]) == {"attendance", "tasks", "feedback"}
    assert b"Across your evidence this year" in response.content
    assert b"All caught up" not in response.content


@pytest.mark.django_db
def test_reviewer_dashboard_prioritises_the_part_b_queue(client, reviewer):
    client.force_login(reviewer)

    response = client.get(reverse("home"))

    assert response.status_code == 200
    assert response.context["review_only"] is True
    assert b"Ready for your review" in response.content

