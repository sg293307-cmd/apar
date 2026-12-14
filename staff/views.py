from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import RoleAssignment
from scoring.constants import BAND_SCORES, Band
from scoring.services import (
    apar_evidence_coverage,
    build_parameter_evidence,
    ensure_rating,
    log_event,
    refresh_suggestion,
    suggest_rating,
)
from tasks.models import AttendanceRecord, FaultTicket, Task

from .forms import StaffProfileForm
from .models import APAR, AcademicYear, Parameter, Rating, StaffProfile
from .services import can_view_staff, visible_apars, visible_staff

TIPS = [
    "Attendance above 95% with no late marks usually supports Very Good or Outstanding for punctuality.",
    "Tickets closed inside the 48-hour target add weight to Reliability and Steps taken to remedy defects.",
    "Overrides are permanent audit records. Write the reason for the record, not just for the officer.",
    "Feedback is anonymous by design — never ask a student to identify their response.",
]


def _staff_base_queryset():
    return StaffProfile.objects.select_related("user", "department", "reporting_officer", "reviewing_officer")


@login_required
def staff_list(request):
    year = AcademicYear.current()
    staff = visible_staff(request.user).select_related("user", "department")
    query = (request.GET.get("q") or "").strip()
    department = (request.GET.get("dept") or "").strip().upper()
    status = (request.GET.get("status") or "").strip().upper()
    if query:
        staff = staff.filter(
            Q(user__first_name__icontains=query)
            | Q(user__last_name__icontains=query)
            | Q(employee_code__icontains=query)
            | Q(designation__icontains=query)
        )
    if department:
        staff = staff.filter(department__code__iexact=department)

    rows = []
    for profile in staff:
        apar = profile.apars.filter(academic_year=year).first() if year else None
        if status and (not apar or apar.status != status):
            continue
        rows.append(
            {
                "staff": profile,
                "apar": apar,
                "can_rate": request.user.is_admin or profile.reporting_officer_id == request.user.id,
                "can_review": request.user.is_admin or profile.reviewing_officer_id == request.user.id,
                "is_self": profile.user_id == request.user.id,
            }
        )

    context = {
        "rows": rows,
        "year": year,
        "query": query,
        "department": department,
        "status": status,
        "statuses": APAR.STATUS_CHOICES,
        "active_department": department,
        "total_staff": len(rows),
        "with_me": sum(1 for r in rows if r["apar"] and r["apar"].reporting_officer_id == request.user.id),
        "finalized": sum(1 for r in rows if r["apar"] and r["apar"].status == APAR.FINALIZED),
    }
    return render(request, "staff/list.html", context)


@login_required
def staff_detail(request, pk):
    staff = get_object_or_404(_staff_base_queryset(), pk=pk)
    if not can_view_staff(request.user, staff):
        raise PermissionDenied("You do not have access to this staff profile.")
    year = AcademicYear.current()
    apar = staff.apars.filter(academic_year=year).first() if year else staff.apars.first()
    start = year.start_date if year else timezone.localdate().replace(month=1, day=1)
    context = {
        "staff": staff,
        "apar": apar,
        "year": year,
        "ratings": apar.ratings.select_related("parameter") if apar else [],
        "attendance": staff.attendance.filter(date__gte=start)[:8],
        "attendance_summary": staff.attendance.filter(date__gte=start).count(),
        "tasks": staff.tasks.all()[:6],
        "tickets": staff.tickets.all()[:6],
        "quiz_attempts": staff.quiz_attempts.select_related("quiz")[:4],
        "is_self": staff.user_id == request.user.id,
        "can_edit": request.user.is_admin,
        "can_rate_now": bool(apar and apar.can_edit_part_a(request.user)),
        "can_review_now": bool(apar and apar.can_edit_part_b(request.user)),
        "can_see_full": (
            request.user.is_admin
            or request.user == staff.reporting_officer
            or request.user == staff.reviewing_officer
        ),
        "active_department": staff.department.code,
    }
    return render(request, "staff/detail.html", context)


@login_required
def staff_edit(request, pk):
    if not request.user.is_admin:
        raise PermissionDenied("Only administrators can edit staff master data.")
    staff = get_object_or_404(_staff_base_queryset(), pk=pk)
    if request.method == "POST":
        form = StaffProfileForm(request.POST, instance=staff)
        if form.is_valid():
            form.save()
            log_event(request.user, "staff.profile_updated", staff, {"employee_code": staff.employee_code})
            messages.success(request, "Staff master data updated.")
            return redirect("staff_detail", pk=staff.pk)
    else:
        form = StaffProfileForm(instance=staff)
    return render(request, "staff/edit.html", {"form": form, "staff": staff, "active_department": staff.department.code})


def _get_apar(user, apar_id):
    apar = get_object_or_404(
        APAR.objects.select_related(
            "staff__user", "staff__department", "academic_year", "reporting_officer", "reviewing_officer"
        ),
        pk=apar_id,
    )
    allowed = (
        user.is_admin
        or user == apar.reporting_officer
        or user == apar.reviewing_officer
        or (apar.staff.user_id == user.id and apar.status == APAR.FINALIZED)
    )
    if not allowed:
        raise PermissionDenied("You do not have access to this APAR.")
    return apar


def _rating_rows(apar):
    ratings = {rating.parameter_id: rating for rating in apar.ratings.select_related("parameter")}
    rows = []
    for parameter in Parameter.objects.filter(is_active=True):
        rating = ratings.get(parameter.pk)
        rows.append(
            {
                "parameter": parameter,
                "rating": rating,
                "rated": bool(rating and rating.final_band),
                "has_evidence": bool(rating and rating.evidence_score is not None),
                "overridden": bool(rating and rating.is_overridden),
            }
        )
    return rows


def _workspace_context(request, apar, parameter):
    import json

    rating, evidence = refresh_suggestion(apar, parameter)
    all_ratings = apar.ratings.select_related("parameter").order_by("parameter__order")
    params = list(Parameter.objects.filter(is_active=True))
    rows = _rating_rows(apar)
    rated_count = sum(1 for row in rows if row["rated"])
    return {
        "apar": apar,
        "staff": apar.staff,
        "year": apar.academic_year,
        "parameter": parameter,
        "rating": rating,
        "evidence": evidence,
        "bands": Band.choices,
        "band_scores": BAND_SCORES,
        "parameter_rows": rows,
        "all_ratings": all_ratings,
        "rated_count": rated_count,
        "total_parameters": len(params),
        "progress_percent": round(rated_count / len(params) * 100) if params else 0,
        "tips": TIPS,
        "tips_json": json.dumps(TIPS),
        "is_locked": apar.is_locked,
        "can_edit": apar.can_edit_part_a(request.user),
        "coverage": apar_evidence_coverage(apar),
    }


@login_required
def rating_workspace(request, apar_id):
    apar = _get_apar(request.user, apar_id)
    rows = _rating_rows(apar)
    parameter = next((row["parameter"] for row in rows if not row["rated"] and row["has_evidence"]), None)
    parameter = parameter or (rows[0]["parameter"] if rows else None)
    if not parameter:
        messages.error(request, "No rating parameters are configured. Ask an administrator.")
        return redirect("staff_detail", pk=apar.staff_id)
    return render(request, "staff/workspace.html", _workspace_context(request, apar, parameter))


@login_required
def rating_parameter(request, apar_id, param_code):
    apar = _get_apar(request.user, apar_id)
    parameter = get_object_or_404(Parameter, code=param_code, is_active=True)
    context = _workspace_context(request, apar, parameter)
    if request.headers.get("HX-Request"):
        return render(request, "staff/partials/rating_swap.html", context)
    return render(request, "staff/workspace.html", context)


@login_required
@require_POST
def rating_save(request, apar_id, param_code):
    apar = _get_apar(request.user, apar_id)
    if not apar.can_edit_part_a(request.user):
        raise PermissionDenied("This APAR is locked or not assigned to you.")
    parameter = get_object_or_404(Parameter, code=param_code, is_active=True)
    # Refresh first so an override is always compared with the current
    # evidence-backed suggestion, even if the page was opened earlier.
    rating, _ = refresh_suggestion(apar, parameter)

    final_band = (request.POST.get("final_band") or "").strip()
    comment = (request.POST.get("comment") or "").strip()
    evidence_note = (request.POST.get("evidence_note") or "").strip()
    save_draft = request.POST.get("save_draft") == "1"

    if final_band and final_band not in Band.values:
        return HttpResponse("Invalid rating value.", status=400)

    is_override = bool(final_band and rating.suggested_band and final_band != rating.suggested_band)
    if is_override and not comment:
        error = "A comment is mandatory when you override the suggested rating."
        if request.headers.get("HX-Request"):
            context = _workspace_context(request, apar, parameter)
            context["error"] = error
            context["rating"].comment = comment
            return render(request, "staff/partials/rating_swap.html", context)
        messages.error(request, error)
        return redirect("rating_parameter", apar_id=apar.pk, param_code=parameter.code)

    rating.final_band = final_band
    rating.comment = comment
    rating.evidence_note = evidence_note
    rating.officer = request.user
    if final_band and not rating.evidence_snapshot:
        rating.evidence_snapshot = {
            "score": float(rating.evidence_score) if rating.evidence_score is not None else None,
            "reasoning": "Captured when the rating was saved.",
        }
    rating.save()
    if final_band:
        rating.record_override(request.user, comment or "Officer selected the suggested band.")
        if apar.status == APAR.DRAFT:
            apar.status = APAR.REPORTING
            apar.save(update_fields=["status", "updated_at"])
            log_event(request.user, "apar.started", apar)
        log_event(
            request.user,
            "rating.override" if is_override else "rating.saved",
            rating,
            {"parameter": parameter.code, "band": final_band, "reason": comment},
        )
    else:
        log_event(request.user, "rating.cleared", rating, {"parameter": parameter.code})

    if request.headers.get("HX-Request"):
        context = _workspace_context(request, apar, parameter)
        context["saved"] = True
        response = render(request, "staff/partials/rating_swap.html", context)
        response["HX-Trigger"] = "ratingSaved"
        return response
    messages.success(request, f"Rating saved for {parameter.display_short}.")
    return redirect("rating_parameter", apar_id=apar.pk, param_code=parameter.code)


@login_required
@require_POST
def apar_submit(request, apar_id):
    apar = _get_apar(request.user, apar_id)
    if not apar.can_edit_part_a(request.user):
        raise PermissionDenied("This APAR cannot be submitted by you.")
    total = Parameter.objects.filter(is_active=True).count()
    rated = apar.ratings.exclude(final_band="").count()
    if rated < total:
        messages.error(
            request,
            f"Rate all {total} parameters before submitting. {total - rated} remaining.",
        )
        return redirect("rating_workspace", apar_id=apar.pk)
    if not apar.reviewing_officer:
        messages.error(request, "Assign a Reviewing Officer to this staff member first.")
        return redirect("rating_workspace", apar_id=apar.pk)
    apar.recalculate_overall()
    apar.final_overall_band = apar.suggested_overall_band
    apar.status = APAR.REVIEWING
    apar.submitted_at = timezone.now()
    apar.save(update_fields=["status", "submitted_at", "final_overall_band", "updated_at"])
    log_event(request.user, "apar.submitted_to_review", apar, {"overall": str(apar.overall_score)})
    messages.success(
        request,
        f"APAR submitted to {apar.reviewing_officer.full_name} for review. Part A is now read-only for you.",
    )
    return redirect("reports_list")


@login_required
def ratings_summary(request, apar_id):
    apar = _get_apar(request.user, apar_id)
    return render(request, "staff/ratings_summary.html", {"apar": apar, "rows": _rating_rows(apar)})


@login_required
@require_POST
def apar_start(request, pk):
    staff = get_object_or_404(StaffProfile, pk=pk)
    if not (request.user.is_admin or request.user == staff.reporting_officer):
        raise PermissionDenied("Only the assigned Reporting Officer or an administrator can start an APAR.")
    year = AcademicYear.current()
    if not year:
        messages.error(request, "Create an active academic year in Settings first.")
        return redirect("staff_detail", pk=staff.pk)
    apar, created = APAR.objects.get_or_create(
        staff=staff,
        academic_year=year,
        defaults={
            "reporting_officer": staff.reporting_officer or request.user,
            "reviewing_officer": staff.reviewing_officer,
            "created_by": request.user,
        },
    )
    if created:
        log_event(request.user, "apar.created", apar)
        messages.success(request, f"APAR {year} started for {staff.user.full_name}.")
    else:
        messages.info(request, "An APAR already exists for this academic year.")
    return redirect("rating_workspace", apar_id=apar.pk)
