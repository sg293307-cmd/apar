from django.conf import settings
from django.db.models import Count, Q

from .models import Department, RoleAssignment, User


def navigation(request):
    user = getattr(request, "user", None)
    context = {
        "nav_departments": Department.objects.filter(is_active=True),
        "nav_active_department": "",
        "nav_notifications": 0,
        "nav_pending_count": 0,
        "is_admin_user": False,
        "allow_demo_login": getattr(settings, "ALLOW_DEMO_LOGIN", False),
    }
    if not user or not user.is_authenticated:
        if context["allow_demo_login"]:
            context["demo_accounts"] = _demo_accounts()
        return context

    context["is_admin_user"] = user.is_admin
    active = request.GET.get("dept", "") if request else ""
    if not active and getattr(user, "department", None):
        active = user.department.code
    context["nav_active_department"] = active.upper()

    # Notifications and pending counts are cheap aggregates, computed lazily.
    from staff.models import APAR

    try:
        if user.is_admin:
            pending = APAR.objects.exclude(status=APAR.FINALIZED).count()
        elif user.has_role(RoleAssignment.REPORTING):
            pending = APAR.objects.filter(
                reporting_officer=user, status__in=[APAR.DRAFT, APAR.REPORTING]
            ).count()
        elif user.has_role(RoleAssignment.REVIEWING):
            pending = APAR.objects.filter(reviewing_officer=user, status=APAR.REVIEWING).count()
        else:
            pending = APAR.objects.filter(staff__user=user, status=APAR.REVIEWING).count()
    except Exception:  # pragma: no cover - during migrations
        pending = 0
    context["nav_pending_count"] = pending
    context["nav_notifications"] = pending
    if context["allow_demo_login"]:
        context["demo_accounts"] = _demo_accounts()
    return context


def _demo_accounts():
    """Only used when ALLOW_DEMO_LOGIN is on, for local evaluation."""
    try:
        assignments = (
            RoleAssignment.objects.filter(is_active=True, role__in=[
                RoleAssignment.ADMIN,
                RoleAssignment.REPORTING,
                RoleAssignment.REVIEWING,
                RoleAssignment.STAFF,
            ])
            .select_related("user")
            .order_by("role", "user__first_name")
        )
    except Exception:  # pragma: no cover - during migrations
        return []
    seen = set()
    accounts = []
    priority = {
        "admin@nitp.ac.in": 0,
        "oic.cs@nitp.ac.in": 1,
        "review@nitp.ac.in": 2,
        "r.kumar@nitp.ac.in": 3,
    }
    assignments = sorted(
        assignments,
        key=lambda a: (priority.get(a.user.email, 100), a.user.first_name, a.user.last_name),
    )
    for assignment in assignments:
        if assignment.user_id in seen or not assignment.user.is_active:
            continue
        seen.add(assignment.user_id)
        accounts.append(
            {
                "email": assignment.user.email,
                "name": assignment.user.full_name,
                "role": assignment.get_role_display(),
            }
        )
    return accounts[:8]
