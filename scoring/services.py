"""The APAR scoring engine.

Every evidence source is normalised to 0–100. Parameter suggestions blend the
sources configured on the parameter using admin-configured weights. Officers
always override the suggestion; the rating model records who/when/why.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

from django.db.models import Avg, Count
from django.utils import timezone

from quiz.models import QuizAttempt
from tasks.models import AttendanceRecord, FaultTicket, Task

from .constants import DEFAULT_THRESHOLDS, BAND_SCORES, Band, band_for_score, score_for_band
from .models import AuditEvent, ScoringSettings


def clamp(value, low=0, high=100):
    return max(low, min(high, float(value)))


def thresholds():
    try:
        return ScoringSettings.load().thresholds
    except Exception:  # pragma: no cover - before migrations
        return DEFAULT_THRESHOLDS


def _round(value, digits=1):
    return float(Decimal(str(value)).quantize(Decimal("1." + "0" * digits), rounding=ROUND_HALF_UP))


def evidence_window(apar):
    return apar.academic_year.start_date, apar.academic_year.end_date


# ---------------------------------------------------------------------------
# Source calculators — each returns a dict with score / summary / metrics
# ---------------------------------------------------------------------------
def attendance_metrics(staff, apar):
    start, end = evidence_window(apar)
    from django.db.models import Q

    records = AttendanceRecord.objects.filter(staff=staff, date__gte=start, date__lte=end)
    counts = records.aggregate(
        total=Count("id"),
        present=Count("id", filter=Q(status=AttendanceRecord.PRESENT)),
        late=Count("id", filter=Q(status=AttendanceRecord.LATE)),
        leave=Count("id", filter=Q(status=AttendanceRecord.LEAVE)),
        absent=Count("id", filter=Q(status=AttendanceRecord.ABSENT)),
        half=Count("id", filter=Q(status=AttendanceRecord.HALF_DAY)),
        late_minutes=Avg("minutes_late"),
    )
    total = counts["total"] or 0
    if not total:
        return {
            "score": None,
            "summary": "No attendance records imported for this academic year.",
            "metrics": {"total": 0},
            "label": "Attendance",
            "available": False,
        }
    weighted_present = counts["present"] + counts["late"] + counts["half"] * 0.5
    rate = weighted_present / total * 100
    late_penalty = counts["late"] * 1.5
    score = clamp(rate - late_penalty)
    return {
        "score": _round(score),
        "summary": (
            f"{counts['present']} present, {counts['late']} late, {counts['leave']} leave and "
            f"{counts['absent']} absent across {total} recorded days."
        ),
        "metrics": {
            "total": total,
            "present": counts["present"],
            "late": counts["late"],
            "leave": counts["leave"],
            "absent": counts["absent"],
            "attendance_rate": _round(rate),
        },
        "label": "Attendance",
        "available": True,
    }


def task_metrics(staff, apar):
    start, end = evidence_window(apar)
    qs = Task.objects.filter(staff=staff, assigned_on__gte=start, assigned_on__lte=end).exclude(
        status=Task.CANCELLED
    )
    total = qs.count()
    if not total:
        return {
            "score": None,
            "summary": "No tasks were assigned in this academic year.",
            "metrics": {"total": 0},
            "label": "Tasks",
            "available": False,
        }
    completed = qs.filter(status=Task.COMPLETED).count()
    on_time = sum(1 for task in qs if task.on_time)
    completion_rate = completed / total * 100
    on_time_rate = on_time / total * 100
    score = clamp(completion_rate * 0.6 + on_time_rate * 0.4)
    return {
        "score": _round(score),
        "summary": (
            f"{completed} of {total} tasks completed; {on_time} finished by the due date "
            f"({ _round(completion_rate) }% completion)."
        ),
        "metrics": {
            "total": total,
            "completed": completed,
            "on_time": on_time,
            "completion_rate": _round(completion_rate),
            "on_time_rate": _round(on_time_rate),
        },
        "label": "Tasks & output",
        "available": True,
    }


def ticket_metrics(staff, apar):
    start, end = evidence_window(apar)
    qs = FaultTicket.objects.filter(staff=staff, opened_at__date__gte=start, opened_at__date__lte=end)
    total = qs.count()
    if not total:
        return {
            "score": None,
            "summary": "No fault tickets were assigned in this academic year.",
            "metrics": {"total": 0},
            "label": "Fault tickets",
            "available": False,
        }
    resolved = qs.filter(status__in=[FaultTicket.RESOLVED, FaultTicket.CLOSED]).count()
    resolution = resolved / total * 100
    settings_obj = ScoringSettings.load()
    target = max(1, settings_obj.target_resolution_hours)
    resolved_tickets = qs.filter(resolved_at__isnull=False)
    hours = [
        (ticket.resolved_at - ticket.opened_at).total_seconds() / 3600 for ticket in resolved_tickets
    ]
    avg_hours = sum(hours) / len(hours) if hours else None
    speed = 0 if avg_hours is None else clamp(100 - max(0, avg_hours - target) / target * 25)
    score = clamp(resolution * 0.65 + speed * 0.35)
    return {
        "score": _round(score),
        "summary": (
            f"{resolved} of {total} tickets resolved; average resolution "
            f"{_round(avg_hours) if avg_hours is not None else '—'} hours (target {target}h)."
        ),
        "metrics": {
            "total": total,
            "resolved": resolved,
            "resolution_rate": _round(resolution),
            "avg_hours": _round(avg_hours) if avg_hours is not None else None,
        },
        "label": "Fault tickets",
        "available": True,
    }


def quiz_metrics(staff, apar, category="TECHNICAL"):
    start, end = evidence_window(apar)
    attempts = QuizAttempt.objects.filter(
        staff=staff,
        quiz__category=category,
        submitted_at__date__gte=start,
        submitted_at__date__lte=end,
    )
    best = attempts.order_by("-percentage").first()
    if not best:
        return {
            "score": None,
            "summary": f"No {category.lower()} quiz attempt recorded this year.",
            "metrics": {"attempts": 0},
            "label": "Quiz",
            "available": False,
        }
    return {
        "score": _round(best.percentage),
        "summary": (
            f"Best {category.title()} quiz score {_round(best.percentage)}% "
            f"({best.score}/{best.max_score} marks, {'passed' if best.passed else 'not passed'})."
        ),
        "metrics": {
            "attempts": attempts.count(),
            "best_percentage": _round(best.percentage),
            "passed": best.passed,
        },
        "label": "Quiz",
        "available": True,
    }


def feedback_metrics(staff, apar):
    campaigns = staff.feedback_campaigns.filter(academic_year=apar.academic_year)
    responses = (
        staff.feedback_campaigns.filter(academic_year=apar.academic_year, responses__isnull=False)
        .aggregate(avg=Avg("responses__overall_score"), n=Count("responses"))
    )
    if not responses["n"]:
        return {
            "score": None,
            "summary": "No anonymous feedback responses received yet.",
            "metrics": {"responses": 0, "campaigns": campaigns.count()},
            "label": "Anonymous feedback",
            "available": False,
        }
    return {
        "score": _round(responses["avg"]),
        "summary": (
            f"{responses['n']} anonymous responses across {campaigns.count()} campaigns; "
            f"average {_round(responses['avg'])}/100."
        ),
        "metrics": {
            "responses": responses["n"],
            "campaigns": campaigns.count(),
            "average": _round(responses["avg"]),
        },
        "label": "Anonymous feedback",
        "available": True,
    }


SOURCE_CALCULATORS = {
    "attendance": lambda staff, apar: attendance_metrics(staff, apar),
    "tasks": lambda staff, apar: task_metrics(staff, apar),
    "tickets": lambda staff, apar: ticket_metrics(staff, apar),
    "quiz": lambda staff, apar: quiz_metrics(staff, apar, "TECHNICAL"),
    "admin_quiz": lambda staff, apar: quiz_metrics(staff, apar, "ADMIN"),
    "feedback": lambda staff, apar: feedback_metrics(staff, apar),
}

SOURCE_LABELS = {
    "attendance": "Attendance",
    "tasks": "Tasks & output",
    "tickets": "Fault tickets",
    "quiz": "Technical quiz",
    "admin_quiz": "Administrative quiz",
    "feedback": "Anonymous feedback",
}


def parameter_weights():
    weights = ScoringSettings.load().source_weights
    return {
        "attendance": weights["attendance"],
        "tasks": weights["tasks"],
        "tickets": weights["tickets"],
        "quiz": weights["quiz"],
        "admin_quiz": weights["quiz"],
        "feedback": weights["feedback"],
    }


def build_parameter_evidence(apar, parameter):
    """Aggregate all sources attached to a parameter into one suggestion."""
    sources = list(parameter.evidence_sources or [])
    if not sources:
        sources = ["attendance", "tasks", "tickets", "quiz", "feedback"]
    results = []
    for key in sources:
        calculator = SOURCE_CALCULATORS.get(key)
        if not calculator:
            continue
        result = calculator(apar.staff, apar)
        result["key"] = key
        results.append(result)

    available = [r for r in results if r.get("available") and r.get("score") is not None]
    weights = parameter_weights()
    total_weight = sum(weights.get(r["key"], 1) for r in available)
    score = None
    if available and total_weight:
        score = sum(r["score"] * weights.get(r["key"], 1) for r in available) / total_weight
        score = _round(score)

    confidence = "low"
    if score is not None:
        confidence = "high" if len(available) >= 2 and all(r["score"] for r in available) else "medium"

    if score is None:
        reasoning = (
            "Not enough evidence has been collected for this parameter yet. "
            "Add attendance, tasks, tickets, a quiz attempt or feedback before rating."
        )
        band = None
    else:
        band = band_for_score(score, thresholds())
        evidence_names = ", ".join(r["label"] for r in available)
        reasoning = (
            f"Based on {evidence_names.lower()}. Weighted evidence score {score}/100 "
            f"places this in the {Band(band).label} band under the current thresholds."
        )

    return {
        "sources": results,
        "score": score,
        "band": band,
        "band_label": Band(band).label if band else "No suggestion",
        "reasoning": reasoning,
        "confidence": confidence,
        "coverage": round(len(available) / len(results) * 100) if results else 0,
    }


def suggest_rating(apar, parameter):
    settings_obj = ScoringSettings.load()
    if not settings_obj.suggestion_enabled:
        return {
            "sources": [],
            "score": None,
            "band": None,
            "band_label": "Suggestions disabled",
            "reasoning": "An administrator has disabled automatic suggestions.",
            "confidence": "none",
            "coverage": 0,
        }
    return build_parameter_evidence(apar, parameter)


def ensure_rating(apar, parameter):
    from staff.models import Rating

    rating, _ = Rating.objects.get_or_create(apar=apar, parameter=parameter)
    return rating


def refresh_suggestion(apar, parameter, save=True):
    rating = ensure_rating(apar, parameter)
    evidence = suggest_rating(apar, parameter)
    rating.evidence_score = evidence["score"] if evidence["score"] is not None else None
    rating.suggested_score = evidence["score"] if evidence["score"] is not None else None
    rating.suggested_band = evidence["band"] or ""
    rating.evidence_snapshot = {
        "score": evidence["score"],
        "sources": evidence["sources"],
        "reasoning": evidence["reasoning"],
        "confidence": evidence["confidence"],
        "generated_at": timezone.now().isoformat(),
    }
    if save:
        rating.save()
    return rating, evidence


def weighted_overall(apar):
    """Weighted average of the officer's final words (not suggestions)."""
    ratings = [r for r in apar.ratings.select_related("parameter") if r.final_band]
    if not ratings:
        return Decimal("0.00")
    numerator = sum(score_for_band(r.final_band) * float(r.parameter.weight) for r in ratings)
    denominator = sum(float(r.parameter.weight) for r in ratings)
    if not denominator:
        return Decimal("0.00")
    return Decimal(str(round(numerator / denominator, 2)))


def apar_evidence_coverage(apar):
    from staff.models import Parameter

    params = list(Parameter.objects.filter(is_active=True))
    ready = 0
    for parameter in params:
        evidence = build_parameter_evidence(apar, parameter)
        if evidence["score"] is not None:
            ready += 1
    return round(ready / len(params) * 100) if params else 0


def ready_suggestions(apar, limit=4):
    """Parameters with enough evidence but no final rating yet, best first."""
    from staff.models import Parameter

    items = []
    rated = {r.parameter_id for r in apar.ratings.exclude(final_band="")}
    for parameter in Parameter.objects.filter(is_active=True):
        if parameter.pk in rated:
            continue
        evidence = build_parameter_evidence(apar, parameter)
        if evidence["score"] is not None:
            items.append(
                {
                    "parameter": parameter,
                    "evidence": evidence,
                    "minutes": 4,
                }
            )
    items.sort(key=lambda item: item["evidence"]["score"], reverse=True)
    return items[:limit]


def log_event(actor, action, target, details=None):
    return AuditEvent.objects.create(
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        action=action,
        target_type=target.__class__.__name__,
        target_id=str(target.pk),
        details=details or {},
    )
