from datetime import date

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import RoleAssignment, User
from staff.models import APAR, AcademicYear, Rating, StaffProfile
from staff.services import default_apar_for, visible_apars
from tasks.models import AttendanceRecord, FaultTicket, Task


def _module_coverage(staff):
    start = timezone.localdate().replace(month=7, day=1)
    if timezone.localdate().month < 7:
        start = start.replace(year=start.year - 1)
    checks = [
        AttendanceRecord.objects.filter(staff=staff, date__gte=start).exists(),
        Task.objects.filter(staff=staff, assigned_on__gte=start).exists(),
        FaultTicket.objects.filter(staff=staff, opened_at__date__gte=start).exists(),
        staff.quiz_attempts.filter(submitted_at__date__gte=start).exists(),
        staff.feedback_campaigns.filter(responses__isnull=False).exists(),
    ]
    return round(sum(1 for check in checks if check) / len(checks) * 100)


def _evidence_percent(apars):
    profiles = {apar.staff_id: apar.staff for apar in apars}
    if not profiles:
        return 0
    return round(sum(_module_coverage(staff) for staff in profiles.values()) / len(profiles))


def _due_label(value):
    if not value:
        return "No deadline"
    return value.strftime("%d %b %Y")


@login_required
def home(request):
    user = request.user
    year = AcademicYear.current()
    role = user.primary_role

    if role is None and not user.is_admin:
        return redirect("awaiting_role")

    my_staff = getattr(user, "staff_profile", None)
    context = {
        "year": year,
        "today": timezone.localdate(),
        "dashboard_mode": "staff" if role == RoleAssignment.STAFF else "officer",
        "stat_cards": [],
        "suggestions": [],
        "pending_cards": [],
        "featured_apar": None,
        "recent_reports": [],
        "my_staff": my_staff,
    }

    if role == RoleAssignment.STAFF and not user.is_admin:
        apar = APAR.objects.filter(staff=my_staff, academic_year=year).first() if my_staff else None
        ratings = apar.ratings.all() if apar else []
        rated = [r for r in ratings if r.final_band]
        context["featured_apar"] = apar
        context["stat_cards"] = [
            {
                "label": "APAR status",
                "value": apar.get_status_display() if apar else "Not started",
                "denominator": "",
                "percent": apar.progress_percent if apar else 0,
                "hint": f"{apar.rated_count}/12 parameters reviewed" if apar else "Your officer will begin soon",
                "tone": "blue",
            },
            {
                "label": "Evidence collected",
                "value": f"{_module_coverage(my_staff)}%" if my_staff else "0%",
                "denominator": "",
                "percent": _module_coverage(my_staff) if my_staff else 0,
                "hint": "Across five evidence modules",
                "tone": "green",
            },
            {
                "label": "Review deadline",
                "value": year.review_deadline.strftime("%d %b") if year else "—",
                "denominator": year.review_deadline.strftime("\u00a0%Y") if year else "",
                "percent": _deadline_percent(year),
                "hint": "Final APAR communication",
                "tone": "purple",
            },
        ]
        if apar:
            context["recent_reports"] = [apar]
        context["pending_tasks"] = (
            Task.objects.filter(staff=my_staff).exclude(status=Task.COMPLETED).order_by("due_on")[:4]
            if my_staff
            else []
        )
        context["evidence_snapshot"] = _evidence_snapshot([my_staff.pk] if my_staff else [])
        return render(request, "home.html", context)

    apars = list(visible_apars(user).filter(academic_year=year))
    if not apars:
        apars = list(visible_apars(user))
    pending = [a for a in apars if a.status != APAR.FINALIZED]
    total = len(apars)
    finalized = total - len(pending)
    context["apars"] = apars
    # Prioritise work that still needs Part A input, then Part B review.
    status_priority = {APAR.DRAFT: 0, APAR.REPORTING: 1, APAR.REVIEWING: 2}
    pending.sort(key=lambda a: (status_priority.get(a.status, 9), a.staff.user.first_name))
    context["pending_apars"] = pending[:4]
    context["recent_reports"] = apars[:5]

    context["stat_cards"] = [
        {
            "label": "APARs pending",
            "value": f"{len(pending)}",
            "denominator": f"/{total}",
            "percent": round(finalized / total * 100) if total else 0,
            "hint": f"{finalized} finalised this cycle",
            "tone": "blue",
        },
        {
            "label": "Evidence collected",
            "value": f"{_evidence_percent(apars)}%",
            "denominator": "",
            "percent": _evidence_percent(apars),
            "hint": "Attendance, tasks, tickets, quizzes, feedback",
            "tone": "green",
        },
        {
            "label": "Review deadline",
            "value": year.review_deadline.strftime("%d %b") if year else "—",
            "denominator": year.review_deadline.strftime("\u00a0%Y") if year else "",
            "percent": _deadline_percent(year),
            "hint": "Submit to Reviewing Officer",
            "tone": "purple",
        },
    ]

    featured = pending[0] if pending else (apars[0] if apars else None)
    if user.has_role(RoleAssignment.REVIEWING) and not user.has_role(RoleAssignment.REPORTING):
        reviewing = [a for a in apars if a.status == APAR.REVIEWING] or apars
        featured = reviewing[0] if reviewing else None
    context["featured_apar"] = featured
    context["review_only"] = (
        not user.is_admin
        and user.has_role(RoleAssignment.REVIEWING)
        and not user.has_role(RoleAssignment.REPORTING)
    )
    context["review_queue"] = [
        a for a in pending if a.status == APAR.REVIEWING and (user.is_admin or a.reviewing_officer_id == user.id)
    ][:3]

    if featured and not context["review_only"]:
        from scoring.services import ready_suggestions

        try:
            suggestions = ready_suggestions(featured, limit=3)
        except Exception:
            suggestions = []
        # If the first item has no evidence-backed suggestions, find one that does.
        if not suggestions and len(pending) > 1:
            for candidate in pending[1:5]:
                if candidate.pk == featured.pk:
                    continue
                try:
                    candidate_suggestions = ready_suggestions(candidate, limit=3)
                except Exception:
                    candidate_suggestions = []
                if candidate_suggestions:
                    featured = candidate
                    suggestions = candidate_suggestions
                    context["featured_apar"] = featured
                    break
        for item in suggestions:
            parameter = item["parameter"]
            evidence = item["evidence"]
            context["suggestions"].append(
                {
                    "title": f"Rate {parameter.display_short} for {featured.staff.user.full_name}",
                    "subtitle": f"Evidence score {evidence['score']}/100 · suggests {evidence['band_label']}",
                    "minutes": item["minutes"],
                    "url": reverse(
                        "rating_parameter",
                        kwargs={"apar_id": featured.pk, "param_code": parameter.code},
                    ),
                    "initial": featured.staff.department.initials,
                }
            )

    context["pending_cards"] = _pending_cards(user, pending, year)
    context["open_tickets"] = FaultTicket.objects.filter(status__in=[FaultTicket.OPEN, FaultTicket.IN_PROGRESS]).count()
    context["evidence_snapshot"] = _evidence_snapshot([a.staff_id for a in apars])
    return render(request, "home.html", context)


def _evidence_snapshot(staff_ids):
    from django.db.models import Q

    from feedback.models import FeedbackResponse, FeedbackToken

    attendance = AttendanceRecord.objects.filter(staff_id__in=staff_ids)
    attendance_total = attendance.count()
    attendance_present = attendance.filter(
        status__in=[AttendanceRecord.PRESENT, AttendanceRecord.LATE, AttendanceRecord.HALF_DAY]
    ).count()
    task_total = Task.objects.filter(staff_id__in=staff_ids).exclude(status=Task.CANCELLED).count()
    task_done = Task.objects.filter(staff_id__in=staff_ids, status=Task.COMPLETED).count()
    tokens = FeedbackToken.objects.filter(campaign__staff_id__in=staff_ids).count()
    responses = FeedbackResponse.objects.filter(campaign__staff_id__in=staff_ids).count()
    return {
        "attendance": round(attendance_present / attendance_total * 100) if attendance_total else 0,
        "tasks": round(task_done / task_total * 100) if task_total else 0,
        "feedback": round(responses / tokens * 100) if tokens else 0,
    }


def _deadline_percent(year):
    if not year:
        return 0
    today = timezone.localdate()
    span = (year.review_deadline - year.start_date).days or 1
    elapsed = (today - year.start_date).days
    remaining = max(0, min(100, round((1 - elapsed / span) * 100)))
    return remaining


def _pending_cards(user, pending, year):
    cards = []
    tones = [("blue", "#1D4ED8"), ("purple", "#A78BFA"), ("green", "#4D7C0F"), ("amber", "#B45309")]
    for index, apar in enumerate(pending[:3]):
        tone, _ = tones[index % len(tones)]
        can_review = user.is_admin or user == apar.reviewing_officer
        can_rate = user.is_admin or user == apar.reporting_officer
        if apar.status == APAR.REVIEWING and can_review:
            title = f"Review Part B — {apar.staff.user.full_name}"
            description = "Part A is complete. Record communicable remarks and finalise the APAR."
            url = reverse("review_apar", args=[apar.pk])
            action = "Start review"
        elif apar.status == APAR.REVIEWING:
            title = f"With Reviewing Officer — {apar.staff.user.full_name}"
            description = "Part A has been submitted and is awaiting the Reviewing Officer."
            url = reverse("report_preview", args=[apar.pk])
            action = "View progress"
        elif can_rate and apar.status == APAR.DRAFT:
            title = f"Start APAR — {apar.staff.user.full_name}"
            description = "Evidence is available. Begin the 12-parameter review for this cycle."
            url = reverse("rating_workspace", args=[apar.pk])
            action = "Start rating"
        elif can_rate:
            title = f"Complete APAR — {apar.staff.user.full_name}"
            remaining = 12 - apar.rated_count
            description = (
                f"{apar.rated_count}/12 parameters rated. "
                + (
                    f"{remaining} still need an evidence-backed comment."
                    if remaining
                    else "All parameters are rated. Submit when your remarks are ready."
                )
            )
            url = reverse("rating_workspace", args=[apar.pk])
            action = "Continue rating"
        else:
            title = f"Part A in progress — {apar.staff.user.full_name}"
            description = "The Reporting Officer is preparing this assessment. Part B opens after submission."
            url = reverse("report_preview", args=[apar.pk])
            action = "View progress"
        cards.append(
            {
                "tone": tone,
                "kicker": apar.status.upper(),
                "title": title,
                "description": description,
                "due": _due_label(year.review_deadline if year else None),
                "status": apar.get_status_display(),
                "status_tone": apar.status_tone,
                "url": url,
                "action": action,
                "staff": apar.staff,
                "initial": apar.staff.department.initials,
            }
        )
    if not cards:
        featured = default_apar_for(user)
        if featured:
            cards.append(
                {
                    "tone": "green",
                    "kicker": "ALL CAUGHT UP",
                    "title": "Every APAR in your queue is finalised",
                    "description": "You can still review the audit trail or download signed PDFs.",
                    "due": _due_label(year.review_deadline if year else None),
                    "status": "Finalized",
                    "status_tone": "status-green",
                    "url": reverse("reports_list"),
                    "action": "Open reports",
                    "staff": featured.staff,
                    "initial": featured.staff.department.initials,
                }
            )
    return cards


@require_POST
def demo_login(request):
    """Local evaluation only. Disabled unless ALLOW_DEMO_LOGIN is on."""
    if not settings.ALLOW_DEMO_LOGIN:
        messages.error(request, "Demo sign-in is disabled on this deployment.")
        return redirect("account_login")
    email = (request.POST.get("email") or "").strip().lower()
    user = User.objects.filter(email=email).first()
    if not user or not email.endswith(f"@{settings.NITP_EMAIL_DOMAIN}"):
        messages.error(request, "Unknown demo account.")
        return redirect("account_login")
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    messages.success(request, f"Signed in as {user.full_name} ({user.primary_role_label}).")
    return redirect("home")


def awaiting_role(request):
    if not request.user.is_authenticated:
        return redirect("account_login")
    if request.user.primary_role or request.user.is_admin:
        return redirect("home")
    return render(request, "accounts/awaiting_role.html")


def health(request):
    return JsonResponse({"status": "ok", "service": "apar-portal", "time": timezone.now().isoformat()})
