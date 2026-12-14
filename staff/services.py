from accounts.models import RoleAssignment

from .models import APAR, StaffProfile


def visible_staff(user):
    """Role-scoped staff queryset. Admins see everyone; staff see themselves."""
    qs = StaffProfile.objects.select_related("user", "department").filter(is_active=True)
    if not user.is_authenticated:
        return qs.none()
    if user.is_admin:
        return qs
    if user.has_role(RoleAssignment.REPORTING):
        return qs.filter(reporting_officer=user) | qs.filter(user=user)
    if user.has_role(RoleAssignment.REVIEWING):
        return qs.filter(reviewing_officer=user) | qs.filter(user=user)
    if user.has_role(RoleAssignment.STAFF):
        return qs.filter(user=user)
    return qs.none()


def visible_apars(user):
    qs = APAR.objects.select_related(
        "staff__user", "staff__department", "academic_year", "reporting_officer", "reviewing_officer"
    )
    if not user.is_authenticated:
        return qs.none()
    if user.is_admin:
        return qs
    if user.has_role(RoleAssignment.REPORTING):
        return qs.filter(reporting_officer=user)
    if user.has_role(RoleAssignment.REVIEWING):
        return qs.filter(reviewing_officer=user)
    if user.has_role(RoleAssignment.STAFF):
        return qs.filter(staff__user=user, status=APAR.FINALIZED)
    return qs.none()


def can_view_staff(user, staff):
    return visible_staff(user).filter(pk=staff.pk).exists()


def default_apar_for(user):
    from .models import AcademicYear

    year = AcademicYear.current()
    if not year:
        return None
    if user.has_role(RoleAssignment.REPORTING):
        return (
            APAR.objects.filter(reporting_officer=user, academic_year=year)
            .exclude(status=APAR.FINALIZED)
            .order_by("staff__user__first_name")
            .first()
        )
    if user.has_role(RoleAssignment.REVIEWING):
        return APAR.objects.filter(reviewing_officer=user, academic_year=year).first()
    return APAR.objects.filter(staff__user=user, academic_year=year).first()
