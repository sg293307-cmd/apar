from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.models import Department, RoleAssignment, User
from staff.models import AcademicYear, Parameter

from .forms import AcademicYearForm, DepartmentForm, RoleForm, ThresholdForm
from .models import AuditEvent, ScoringSettings
from .services import log_event


def _admin_guard(request):
    if not request.user.is_authenticated:
        return redirect("account_login")
    if not request.user.is_admin:
        raise PermissionDenied("Administrator access is required.")
    return None


@login_required
def settings_home(request):
    response = _admin_guard(request)
    if response:
        return response
    settings_obj = ScoringSettings.load()
    context = {
        "settings_obj": settings_obj,
        "threshold_form": ThresholdForm(instance=settings_obj),
        "year_form": AcademicYearForm(),
        "role_form": RoleForm(),
        "department_form": DepartmentForm(),
        "years": AcademicYear.objects.all(),
        "parameters": Parameter.objects.filter(is_active=True),
        "assignments": RoleAssignment.objects.select_related("user", "department").filter(is_active=True),
        "departments": Department.objects.all(),
        "recent_audit": AuditEvent.objects.select_related("actor")[:12],
        "active_year": AcademicYear.current(),
    }
    return render(request, "settings/home.html", context)


@login_required
@require_POST
def save_thresholds(request):
    response = _admin_guard(request)
    if response:
        return response
    settings_obj = ScoringSettings.load()
    form = ThresholdForm(request.POST, instance=settings_obj)
    if form.is_valid():
        obj = form.save(commit=False)
        obj.updated_by = request.user
        obj.save()
        log_event(request.user, "settings.thresholds_updated", obj, form.cleaned_data)
        messages.success(request, "Scoring thresholds updated. New suggestions use these bands immediately.")
    else:
        messages.error(request, "Thresholds were not saved: " + " ".join(form.errors.get("__all__", ["Check the values."])))
    return redirect("settings_home")


@login_required
@require_POST
def save_year(request):
    response = _admin_guard(request)
    if response:
        return response
    form = AcademicYearForm(request.POST)
    if form.is_valid():
        year = form.save()
        log_event(request.user, "settings.year_created", year, {"name": year.name})
        messages.success(request, f"Academic year {year.name} saved.")
    else:
        messages.error(request, "Academic year not saved: " + " ".join(form.errors.get("__all__", ["Check the dates."])))
    return redirect("settings_home")


@login_required
@require_POST
def activate_year(request, pk):
    response = _admin_guard(request)
    if response:
        return response
    year = get_object_or_404(AcademicYear, pk=pk)
    year.is_active = True
    year.save()
    log_event(request.user, "settings.year_activated", year)
    messages.success(request, f"{year.name} is now the active academic year.")
    return redirect("settings_home")


@login_required
@require_POST
def save_weights(request):
    response = _admin_guard(request)
    if response:
        return response
    updated = 0
    for parameter in Parameter.objects.filter(is_active=True):
        raw = request.POST.get(f"weight_{parameter.pk}")
        try:
            value = round(float(raw), 2)
        except (TypeError, ValueError):
            continue
        if 0.25 <= value <= 5:
            parameter.weight = value
            parameter.save(update_fields=["weight"])
            updated += 1
    log_event(request.user, "settings.weights_updated", AcademicYear.current() or request.user, {"count": updated})
    messages.success(request, f"Updated weights for {updated} parameters.")
    return redirect("settings_home")


@login_required
@require_POST
def add_role(request):
    response = _admin_guard(request)
    if response:
        return response
    form = RoleForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Role not added: " + " ".join(sum(form.errors.values(), [])))
        return redirect("settings_home")
    email = form.cleaned_data["email"]
    user, created = User.objects.get_or_create(
        email=email,
        defaults={
            "first_name": email.split("@")[0].replace(".", " ").title(),
            "last_name": "",
            "is_active": True,
        },
    )
    if created:
        user.set_unusable_password()
        user.save()
    assignment, was_created = RoleAssignment.objects.get_or_create(
        user=user,
        role=form.cleaned_data["role"],
        department=form.cleaned_data["department"],
        defaults={"notes": form.cleaned_data["notes"]},
    )
    if was_created:
        log_event(request.user, "settings.role_added", assignment, {"email": email, "role": assignment.role})
        messages.success(request, f"{assignment.get_role_display()} role granted to {email}.")
    else:
        messages.info(request, "That role mapping already exists.")
    return redirect("settings_home")


@login_required
@require_POST
def toggle_role(request, pk):
    response = _admin_guard(request)
    if response:
        return response
    assignment = get_object_or_404(RoleAssignment, pk=pk)
    if assignment.user_id == request.user.id and assignment.role == RoleAssignment.ADMIN:
        messages.error(request, "You cannot remove your own admin role.")
        return redirect("settings_home")
    assignment.is_active = not assignment.is_active
    assignment.save(update_fields=["is_active"])
    log_event(request.user, "settings.role_toggled", assignment, {"active": assignment.is_active})
    messages.success(request, "Role mapping updated.")
    return redirect("settings_home")


@login_required
@require_POST
def add_department(request):
    response = _admin_guard(request)
    if response:
        return response
    form = DepartmentForm(request.POST)
    if form.is_valid():
        department = form.save()
        log_event(request.user, "settings.department_added", department)
        messages.success(request, f"Department {department.code} added.")
    else:
        messages.error(request, "Department not added: " + " ".join(sum(form.errors.values(), [])))
    return redirect("settings_home")
