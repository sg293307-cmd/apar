import io
from datetime import datetime, time
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import RoleAssignment
from scoring.services import log_event
from staff.models import AcademicYear
from staff.services import visible_staff

from .forms import FeedbackCampaignForm
from .models import FEEDBACK_QUESTIONS, FeedbackCampaign, FeedbackResponse, FeedbackToken


def _staff_scope(request):
    return visible_staff(request.user)


@login_required
def feedback_list(request):
    year = AcademicYear.current()
    campaigns = FeedbackCampaign.objects.filter(staff__in=_staff_scope(request)).select_related(
        "staff__user", "academic_year"
    )
    if year:
        campaigns = campaigns.filter(academic_year=year)
    can_manage = request.user.is_admin or request.user.has_role(RoleAssignment.REPORTING)
    form = None
    if can_manage:
        if request.method == "POST":
            form = FeedbackCampaignForm(request.POST, staff_queryset=_staff_scope(request), year=year)
            if form.is_valid():
                campaign = form.save(commit=False)
                campaign.academic_year = year
                campaign.created_by = request.user
                campaign.save()
                log_event(request.user, "feedback.campaign_created", campaign)
                messages.success(request, "Feedback campaign created. Generate one-time links next.")
                return redirect("feedback_detail", pk=campaign.pk)
        else:
            form = FeedbackCampaignForm(staff_queryset=_staff_scope(request), year=year)
    context = {
        "campaigns": campaigns.annotate(response_total=Count("responses")),
        "can_manage": can_manage,
        "form": form,
        "year": year,
        "total_responses": FeedbackResponse.objects.filter(campaign__in=campaigns).count(),
        "active_tokens": FeedbackToken.objects.filter(
            campaign__in=campaigns, used_at__isnull=True
        ).count(),
    }
    return render(request, "feedback/list.html", context)


@login_required
def feedback_detail(request, pk):
    campaign = get_object_or_404(
        FeedbackCampaign.objects.select_related("staff__user", "academic_year"), pk=pk
    )
    if campaign.staff_id not in set(_staff_scope(request).values_list("id", flat=True)):
        raise PermissionDenied("You do not have access to this campaign.")
    responses = campaign.responses.all()
    question_stats = []
    for key, text in FEEDBACK_QUESTIONS:
        values = [r.scores.get(key, 0) for r in responses if r.scores.get(key)]
        average = round(sum(values) / len(values), 2) if values else 0
        question_stats.append({"key": key, "text": text, "average": average, "percent": round(average / 5 * 100)})
    tokens = campaign.tokens.all()
    can_manage = request.user.is_admin or request.user.has_role(RoleAssignment.REPORTING)
    public_links = []
    for token in tokens.filter(used_at__isnull=True)[:12]:
        url = request.build_absolute_uri(reverse("feedback_public", args=[token.token]))
        public_links.append({"token": token, "url": url})
    context = {
        "campaign": campaign,
        "responses": responses[:20],
        "question_stats": question_stats,
        "tokens": tokens,
        "public_links": public_links,
        "can_manage": can_manage,
        "used_tokens": tokens.filter(used_at__isnull=False).count(),
        "unused_tokens": tokens.filter(used_at__isnull=True).count(),
        "active_department": campaign.staff.department.code,
    }
    return render(request, "feedback/detail.html", context)


@login_required
@require_POST
def generate_tokens(request, pk):
    campaign = get_object_or_404(FeedbackCampaign.objects.select_related("staff"), pk=pk)
    if not (request.user.is_admin or request.user.has_role(RoleAssignment.REPORTING)):
        raise PermissionDenied("Only officers can generate feedback links.")
    try:
        count = int(request.POST.get("count", "10"))
    except ValueError:
        count = 10
    count = max(1, min(200, count))
    expires_at = timezone.make_aware(datetime.combine(campaign.closes_at, time.max))
    FeedbackToken.objects.bulk_create(
        [FeedbackToken(campaign=campaign, expires_at=expires_at) for _ in range(count)]
    )
    log_event(request.user, "feedback.tokens_generated", campaign, {"count": count})
    messages.success(request, f"{count} one-time feedback links generated.")
    return redirect("feedback_detail", pk=campaign.pk)


def _valid_token(token_uuid):
    return FeedbackToken.objects.select_related(
        "campaign__staff__user", "campaign__staff__department"
    ).filter(token=token_uuid).first()


def public_form(request, token):
    token_obj = _valid_token(token)
    if not token_obj:
        return render(request, "feedback/public_invalid.html", status=404)
    if not token_obj.is_valid:
        return render(request, "feedback/public_used.html", {"token": token_obj})
    return render(
        request,
        "feedback/public_form.html",
        {
            "token": token_obj,
            "campaign": token_obj.campaign,
            "questions": FEEDBACK_QUESTIONS,
        },
    )


def public_submit(request, token):
    if request.method != "POST":
        return redirect("feedback_public", token=token)
    token_obj = _valid_token(token)
    if not token_obj or not token_obj.is_valid:
        return render(request, "feedback/public_used.html", {"token": token_obj}, status=410)

    scores = {}
    for key, _ in FEEDBACK_QUESTIONS:
        try:
            value = int(request.POST.get(key, "0"))
        except ValueError:
            value = 0
        if value < 1 or value > 5:
            messages.error(request, "Please answer every question from 1 to 5.")
            return redirect("feedback_public", token=token)
        scores[key] = value

    average = sum(scores.values()) / len(scores)
    overall = Decimal(str(round(average / 5 * 100, 2)))
    with transaction.atomic():
        token_obj = FeedbackToken.objects.select_for_update().get(pk=token_obj.pk)
        if not token_obj.is_valid:
            return render(request, "feedback/public_used.html", {"token": token_obj}, status=410)
        token_obj.used_at = timezone.now()
        token_obj.save(update_fields=["used_at"])
        FeedbackResponse.objects.create(
            campaign=token_obj.campaign,
            scores=scores,
            comment=(request.POST.get("comment") or "")[:2000],
            overall_score=overall,
        )
    return redirect("feedback_thanks")


def thanks(request):
    return render(request, "feedback/thanks.html")


def token_qr(request, token):
    token_obj = get_object_or_404(FeedbackToken, token=token)
    url = request.build_absolute_uri(reverse("feedback_public", args=[token]))
    try:
        import qrcode
        import qrcode.image.svg

        image = qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=2)
        buffer = io.BytesIO()
        image.save(buffer)
        return HttpResponse(buffer.getvalue(), content_type="image/svg+xml")
    except Exception:
        # Plain fallback keeps the link usable if the QR dependency is absent.
        return HttpResponse(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="240" height="240">'
            f'<rect width="240" height="240" fill="#F7F8FA"/>'
            f'<text x="120" y="120" text-anchor="middle" font-family="sans-serif" font-size="12" fill="#0F172A">'
            f"QR unavailable — copy link</text></svg>",
            content_type="image/svg+xml",
        )
