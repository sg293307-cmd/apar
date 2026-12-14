from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import RoleAssignment
from scoring.constants import PART_B_ASSESSMENTS, Band
from scoring.services import log_event
from staff.models import APAR, AcademicYear, Rating, RatingOverrideLog
from staff.services import visible_apars

PART_B_FIELDS = [
    "length_of_service",
    "part_b_assessment",
    "communicable_remarks",
    "development_suggestions",
    "other_comments",
]


def _get_apar(user, pk, allow_staff=False):
    apar = get_object_or_404(
        APAR.objects.select_related(
            "staff__user",
            "staff__department",
            "academic_year",
            "reporting_officer",
            "reviewing_officer",
            "created_by",
        ),
        pk=pk,
    )
    if user.is_admin or user == apar.reporting_officer or user == apar.reviewing_officer:
        return apar
    if allow_staff and apar.staff.user_id == user.id:
        return apar
    raise PermissionDenied("You do not have access to this APAR.")


@login_required
def reports_list(request):
    user = request.user
    year = AcademicYear.current()
    apars = visible_apars(user).order_by("-academic_year__start_date", "staff__user__first_name")
    if year:
        apars = apars.filter(academic_year=year)
    status = (request.GET.get("status") or "").upper()
    if status:
        apars = apars.filter(status=status)
    is_staff_only = (
        user.has_role(RoleAssignment.STAFF)
        and not user.has_role(RoleAssignment.REPORTING, RoleAssignment.REVIEWING)
        and not user.is_admin
    )
    own_apars = APAR.objects.none()
    if is_staff_only:
        own_apars = APAR.objects.filter(staff__user=user).select_related("academic_year", "staff")
    context = {
        "apars": apars,
        "own_apars": own_apars,
        "year": year,
        "status": status,
        "statuses": APAR.STATUS_CHOICES,
        "is_staff_only": is_staff_only,
        "finalized_count": apars.filter(status=APAR.FINALIZED).count(),
    }
    return render(request, "reports/list.html", context)


@login_required
def report_preview(request, pk):
    apar = _get_apar(request.user, pk, allow_staff=True)
    if apar.staff.user_id == request.user.id and not request.user.has_role(
        RoleAssignment.REPORTING, RoleAssignment.REVIEWING
    ) and not request.user.is_admin:
        return redirect("staff_remarks", pk=apar.pk)
    return _render_document(request, apar, pdf=False)


@login_required
def report_pdf(request, pk):
    apar = _get_apar(request.user, pk, allow_staff=True)
    if apar.staff.user_id == request.user.id and not request.user.has_role(
        RoleAssignment.REPORTING, RoleAssignment.REVIEWING
    ) and not request.user.is_admin:
        raise PermissionDenied("The full APAR is not available to staff. See your communicated remarks.")
    html = render_to_string(
        "reports/apar_pdf.html",
        _document_context(apar, pdf=True),
        request=request,
    )
    try:
        from weasyprint import HTML

        pdf = HTML(string=html, base_url=str(settings.BASE_DIR)).write_pdf()
    except Exception as exc:  # pragma: no cover - environment dependent
        return HttpResponse(
            "PDF rendering is unavailable on this server. Install the WeasyPrint system "
            f"dependencies (see README). Details: {exc}",
            status=503,
            content_type="text/plain",
        )
    filename = f"APAR_{apar.academic_year.name}_{apar.staff.employee_code}.pdf".replace(" ", "_")
    response = HttpResponse(pdf, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    log_event(request.user, "report.pdf_downloaded", apar)
    return response


def _document_context(apar, pdf=False):
    from staff.models import Parameter

    ratings = {
        rating.parameter_id: rating
        for rating in apar.ratings.select_related("parameter").order_by("parameter__order")
    }
    document_rows = [
        {"parameter": parameter, "rating": ratings.get(parameter.pk)}
        for parameter in Parameter.objects.filter(is_active=True)
    ]
    logo = settings.BASE_DIR / "static" / "img" / "nitp-emblem.svg"
    return {
        "apar": apar,
        "staff": apar.staff,
        "year": apar.academic_year,
        "ratings": list(ratings.values()),
        "document_rows": document_rows,
        "override_logs": apar.override_logs.select_related("parameter", "officer")[:20],
        "logo_src": logo.as_uri() if pdf else "/static/img/nitp-emblem.svg",
        "pdf_mode": pdf,
        "generated_on": timezone.localdate(),
        "is_provisional": apar.status != APAR.FINALIZED,
        "part_b_assessments": PART_B_ASSESSMENTS,
    }


def _render_document(request, apar, pdf=False):
    context = _document_context(apar, pdf)
    context["active_department"] = apar.staff.department.code
    context["can_review"] = apar.can_edit_part_b(request.user)
    return render(request, "reports/preview.html", context)


@login_required
def review_apar(request, pk):
    apar = _get_apar(request.user, pk)
    if not apar.can_edit_part_b(request.user) and not apar.is_locked:
        raise PermissionDenied("This APAR is not awaiting your review.")
    if request.method == "POST":
        if not apar.can_edit_part_b(request.user):
            raise PermissionDenied("This APAR is locked or not assigned to you for review.")
        assessment = (request.POST.get("part_b_assessment") or "").strip()
        if assessment not in dict(PART_B_ASSESSMENTS):
            messages.error(request, "Choose an overall assessment for Part B.")
            return redirect("review_apar", pk=apar.pk)
        communicable = (request.POST.get("communicable_remarks") or "").strip()
        if not communicable:
            messages.error(request, "Communicable remarks are mandatory.")
            return redirect("review_apar", pk=apar.pk)
        for field in PART_B_FIELDS:
            setattr(apar, field, (request.POST.get(field) or "").strip())
        action = request.POST.get("action", "save")
        apar.reviewed_at = timezone.now()
        if action == "finalize":
            apar.status = APAR.FINALIZED
            apar.finalized_at = timezone.now()
            if not apar.overall_score:
                apar.recalculate_overall()
            apar.final_overall_band = apar.final_overall_band or apar.suggested_overall_band
            log_event(
                request.user,
                "apar.finalized",
                apar,
                {"overall": str(apar.overall_score), "assessment": apar.part_b_assessment},
            )
            apar.save()
            messages.success(request, "APAR finalised and locked. The staff member can now see the communicated remarks.")
            return redirect("report_preview", pk=apar.pk)
        apar.save()
        log_event(request.user, "apar.part_b_saved", apar)
        messages.success(request, "Part B saved as a draft. Finalise when the remarks are ready to communicate.")
        return redirect("review_apar", pk=apar.pk)
    return render(
        request,
        "reports/review.html",
        {
            "apar": apar,
            "ratings": apar.ratings.select_related("parameter"),
            "assessments": PART_B_ASSESSMENTS,
            "can_edit": apar.can_edit_part_b(request.user),
            "active_department": apar.staff.department.code,
        },
    )


@login_required
@require_POST
def finalize_apar(request, pk):
    apar = _get_apar(request.user, pk)
    if not apar.can_edit_part_b(request.user):
        raise PermissionDenied("Only the Reviewing Officer can finalise this APAR.")
    if not apar.communicable_remarks or not apar.part_b_assessment:
        messages.error(request, "Complete the Part B assessment and communicable remarks before finalising.")
        return redirect("review_apar", pk=apar.pk)
    apar.status = APAR.FINALIZED
    apar.reviewed_at = timezone.now()
    apar.finalized_at = timezone.now()
    apar.final_overall_band = apar.final_overall_band or apar.suggested_overall_band
    apar.save()
    log_event(request.user, "apar.finalized", apar)
    messages.success(request, "APAR finalised and locked.")
    return redirect("report_preview", pk=apar.pk)


@login_required
def staff_remarks(request, pk):
    apar = _get_apar(request.user, pk, allow_staff=True)
    if apar.staff.user_id != request.user.id and not request.user.is_admin:
        raise PermissionDenied("These remarks belong to another staff member.")
    if apar.status != APAR.FINALIZED and not request.user.is_admin:
        messages.info(request, "Your APAR is still in process. Remarks appear here after finalisation.")
    ratings = apar.ratings.select_related("parameter") if apar.status == APAR.FINALIZED else []
    context = {
        "apar": apar,
        "ratings": ratings,
        "active_department": apar.staff.department.code,
        "part_b_assessments": PART_B_ASSESSMENTS,
    }
    return render(request, "reports/remarks.html", context)


@login_required
def report_history(request, pk):
    apar = _get_apar(request.user, pk)
    if not (request.user.is_admin or request.user == apar.reporting_officer or request.user == apar.reviewing_officer):
        raise PermissionDenied("Audit history is restricted to officers and administrators.")
    from scoring.models import AuditEvent

    history = list(apar.history.all().select_related("history_user")[:25])
    rating_history = (
        Rating.history.filter(apar=apar)
        .select_related("history_user", "parameter")
        .order_by("-history_date")[:40]
    )
    context = {
        "apar": apar,
        "history": history,
        "rating_history": rating_history,
        "override_logs": RatingOverrideLog.objects.filter(apar=apar).select_related("parameter", "officer"),
        "events": AuditEvent.objects.filter(target_type="APAR", target_id=str(apar.pk))[:25],
        "active_department": apar.staff.department.code,
    }
    return render(request, "reports/history.html", context)
