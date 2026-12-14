import csv
import io
from datetime import datetime, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import RoleAssignment
from scoring.services import log_event
from staff.models import AcademicYear, StaffProfile
from staff.services import visible_staff

from .forms import FaultTicketForm, TaskForm
from .models import AttendanceRecord, FaultTicket, Task


def _scope(user):
    """Return the staff profiles whose evidence this user may see."""
    return visible_staff(user)


def _year_start(year):
    return year.start_date if year else timezone.localdate().replace(month=1, day=1)


def _selected_staff(request, queryset):
    raw = request.GET.get("staff") or request.POST.get("staff") or ""
    if raw.isdigit():
        match = queryset.filter(pk=int(raw)).first()
        if match:
            return match
    if request.user.has_role(RoleAssignment.STAFF):
        return queryset.filter(user=request.user).first()
    return None


@login_required
def evidence_hub(request):
    year = AcademicYear.current()
    start = _year_start(year)
    staff_qs = _scope(request.user)
    staff_ids = list(staff_qs.values_list("id", flat=True))
    staff = _selected_staff(request, staff_qs)
    if staff:
        staff_ids = [staff.pk]

    attendance = AttendanceRecord.objects.filter(staff_id__in=staff_ids, date__gte=start)
    attendance_stats = attendance.aggregate(
        total=Count("id"),
        present=Count("id", filter=Q(status=AttendanceRecord.PRESENT)),
        late=Count("id", filter=Q(status=AttendanceRecord.LATE)),
        absent=Count("id", filter=Q(status=AttendanceRecord.ABSENT)),
    )
    tasks = Task.objects.filter(staff_id__in=staff_ids, assigned_on__gte=start)
    task_stats = tasks.aggregate(
        total=Count("id"),
        completed=Count("id", filter=Q(status=Task.COMPLETED)),
    )
    tickets = FaultTicket.objects.filter(staff_id__in=staff_ids, opened_at__date__gte=start)
    ticket_stats = tickets.aggregate(
        total=Count("id"),
        resolved=Count("id", filter=Q(status__in=[FaultTicket.RESOLVED, FaultTicket.CLOSED])),
    )
    attempts = (
        StaffProfile.objects.filter(pk__in=staff_ids)
        .values("quiz_attempts__quiz__category")
        .annotate(n=Count("quiz_attempts"))
    )
    from feedback.models import FeedbackResponse

    feedback_count = FeedbackResponse.objects.filter(campaign__staff_id__in=staff_ids).count()

    modules = [
        {
            "key": "attendance",
            "title": "Attendance register",
            "description": "Monthly CSV import from the biometric register.",
            "icon": "calendar",
            "value": f"{attendance_stats['total']} days",
            "detail": f"{attendance_stats['late']} late · {attendance_stats['absent']} absent",
            "percent": round(attendance_stats["present"] / attendance_stats["total"] * 100)
            if attendance_stats["total"]
            else 0,
            "url": "attendance",
            "accent": "lime",
        },
        {
            "key": "tasks",
            "title": "Tasks & output",
            "description": "Assigned lab work, projects and completion evidence.",
            "icon": "check",
            "value": f"{task_stats['completed']}/{task_stats['total']}",
            "detail": "Tasks completed this year",
            "percent": round(task_stats["completed"] / task_stats["total"] * 100)
            if task_stats["total"]
            else 0,
            "url": "task_list",
            "accent": "blue",
        },
        {
            "key": "tickets",
            "title": "Fault tickets",
            "description": "Equipment faults reported, resolved and response times.",
            "icon": "wrench",
            "value": f"{ticket_stats['resolved']}/{ticket_stats['total']}",
            "detail": "Tickets resolved",
            "percent": round(ticket_stats["resolved"] / ticket_stats["total"] * 100)
            if ticket_stats["total"]
            else 0,
            "url": "ticket_list",
            "accent": "purple",
        },
        {
            "key": "quiz",
            "title": "Knowledge quizzes",
            "description": "Auto-graded MCQs for technical and administrative knowledge.",
            "icon": "book",
            "value": f"{sum(row['n'] for row in attempts)} attempts",
            "detail": "Best score feeds the suggestion",
            "percent": 100 if attempts else 0,
            "url": "quiz_list",
            "accent": "amber",
        },
        {
            "key": "feedback",
            "title": "Anonymous feedback",
            "description": "One-time links for students and colleagues.",
            "icon": "message",
            "value": f"{feedback_count}",
            "detail": "Anonymous responses received",
            "percent": 100 if feedback_count else 0,
            "url": "feedback_list",
            "accent": "pink",
        },
    ]

    # Chart data — monthly attendance and task completion.
    months = []
    present_series = []
    late_series = []
    completed_series = []
    cursor = start
    for _ in range(6):
        next_month = (cursor.replace(day=28) + timedelta(days=4)).replace(day=1)
        label = cursor.strftime("%b")
        months.append(label)
        window = attendance.filter(date__gte=cursor, date__lt=next_month)
        present_series.append(window.filter(status__in=[AttendanceRecord.PRESENT, AttendanceRecord.LATE]).count())
        late_series.append(window.filter(status=AttendanceRecord.LATE).count())
        completed_series.append(
            tasks.filter(completed_on__gte=cursor, completed_on__lt=next_month).count()
        )
        cursor = next_month

    context = {
        "year": year,
        "staff": staff,
        "staff_options": staff_qs,
        "modules": modules,
        "chart_data": {
            "labels": months,
            "present": present_series,
            "late": late_series,
            "completed": completed_series,
        },
        "recent_tasks": tasks.select_related("staff__user").order_by("-assigned_on")[:5],
        "recent_tickets": tickets.select_related("staff__user").order_by("-opened_at")[:5],
        "active_department": staff.department.code if staff else "",
    }
    return render(request, "tasks/hub.html", context)


@login_required
def attendance(request):
    year = AcademicYear.current()
    start = _year_start(year)
    staff_qs = _scope(request.user)
    staff = _selected_staff(request, staff_qs)
    records = AttendanceRecord.objects.filter(staff__in=staff_qs, date__gte=start).select_related(
        "staff__user"
    )
    if staff:
        records = records.filter(staff=staff)
    summary = records.aggregate(
        total=Count("id"),
        present=Count("id", filter=Q(status=AttendanceRecord.PRESENT)),
        late=Count("id", filter=Q(status=AttendanceRecord.LATE)),
        leave=Count("id", filter=Q(status=AttendanceRecord.LEAVE)),
        absent=Count("id", filter=Q(status=AttendanceRecord.ABSENT)),
    )
    context = {
        "year": year,
        "staff": staff,
        "staff_options": staff_qs,
        "records": records[:60],
        "summary": summary,
        "attendance_rate": round((summary["present"] + summary["late"]) / summary["total"] * 100)
        if summary["total"]
        else 0,
        "status_choices": AttendanceRecord.STATUS_CHOICES,
        "active_department": staff.department.code if staff else "",
    }
    return render(request, "tasks/attendance.html", context)


@login_required
@require_POST
def attendance_import(request):
    staff_qs = _scope(request.user)
    staff = _selected_staff(request, staff_qs)
    upload = request.FILES.get("csv_file")
    if not staff or not upload:
        messages.error(request, "Choose a staff member and a CSV file.")
        return redirect("attendance")
    if not (request.user.is_admin or request.user.has_role(RoleAssignment.REPORTING) or request.user == staff.user):
        raise PermissionDenied("You cannot import attendance for this staff member.")
    try:
        decoded = upload.read().decode("utf-8-sig")
    except UnicodeDecodeError:
        messages.error(request, "The CSV must be UTF-8 encoded.")
        return redirect(f"/evidence/attendance/?staff={staff.pk}")
    reader = csv.DictReader(io.StringIO(decoded))
    created = updated = errors = 0
    valid_statuses = {choice for choice, _ in AttendanceRecord.STATUS_CHOICES}
    for index, row in enumerate(reader, start=2):
        raw_date = (row.get("date") or "").strip()
        status = (row.get("status") or "PRESENT").strip().upper().replace(" ", "_")
        minutes = (row.get("minutes_late") or "0").strip() or "0"
        try:
            date_value = datetime.strptime(raw_date, "%Y-%m-%d").date()
            if status not in valid_statuses:
                raise ValueError("bad status")
            minutes_value = max(0, int(minutes))
            _, was_created = AttendanceRecord.objects.update_or_create(
                staff=staff,
                date=date_value,
                defaults={
                    "status": status,
                    "minutes_late": minutes_value,
                    "remarks": (row.get("remarks") or "")[:160],
                    "source": "csv",
                },
            )
            created += int(was_created)
            updated += int(not was_created)
        except (ValueError, TypeError):
            errors += 1
    log_event(request.user, "attendance.imported", staff, {"created": created, "updated": updated, "errors": errors})
    messages.success(request, f"Imported attendance: {created} new, {updated} updated, {errors} skipped.")
    return redirect(f"/evidence/attendance/?staff={staff.pk}")


@login_required
def attendance_sample(request):
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="attendance-template.csv"'
    response.write("date,status,minutes_late,remarks\n")
    response.write("2026-07-01,PRESENT,0,\n2026-07-02,LATE,12,Traffic\n2026-07-03,LEAVE,0,Approved\n")
    return response


def _can_manage(user, staff):
    return (
        user.is_admin
        or user.has_role(RoleAssignment.REPORTING)
        or (staff and staff.user_id == user.id)
    )


@login_required
def task_list(request):
    staff_qs = _scope(request.user)
    staff = _selected_staff(request, staff_qs)
    tasks = Task.objects.filter(staff__in=staff_qs).select_related("staff__user", "assigned_by")
    if staff:
        tasks = tasks.filter(staff=staff)
    status = (request.GET.get("status") or "").upper()
    if status:
        tasks = tasks.filter(status=status)
    form = None
    if request.user.is_admin or request.user.has_role(RoleAssignment.REPORTING):
        if request.method == "POST":
            form = TaskForm(request.POST, staff_queryset=staff_qs)
            if form.is_valid():
                task = form.save(commit=False)
                task.assigned_by = request.user
                task.save()
                log_event(request.user, "task.created", task, {"staff": task.staff_id})
                messages.success(request, "Task assigned.")
                return redirect("task_list")
        else:
            form = TaskForm(staff_queryset=staff_qs, initial={"staff": staff})
    context = {
        "staff": staff,
        "staff_options": staff_qs,
        "tasks": tasks[:80],
        "form": form,
        "status": status,
        "statuses": Task.STATUS_CHOICES,
        "can_manage": request.user.is_admin or request.user.has_role(RoleAssignment.REPORTING),
        "active_department": staff.department.code if staff else "",
        "counts": {
            "all": tasks.count(),
            "done": tasks.filter(status=Task.COMPLETED).count(),
            "overdue": sum(1 for task in tasks if task.is_overdue),
        },
    }
    return render(request, "tasks/tasks.html", context)


@login_required
@require_POST
def task_complete(request, pk):
    task = get_object_or_404(Task.objects.select_related("staff__user"), pk=pk)
    if not _can_manage(request.user, task.staff):
        raise PermissionDenied("You cannot update this task.")
    task.status = Task.COMPLETED
    task.completed_on = timezone.localdate()
    task.review_note = (request.POST.get("review_note") or "")[:240]
    task.save()
    log_event(request.user, "task.completed", task, {"on_time": task.on_time})
    messages.success(request, f"“{task.title}” marked complete.")
    return redirect(request.META.get("HTTP_REFERER") or "task_list")


@login_required
def ticket_list(request):
    staff_qs = _scope(request.user)
    staff = _selected_staff(request, staff_qs)
    tickets = FaultTicket.objects.select_related("staff__user")
    if request.user.has_role(RoleAssignment.STAFF) and not request.user.is_admin:
        tickets = tickets.filter(staff__in=staff_qs)
    elif not request.user.is_admin:
        tickets = tickets.filter(Q(staff__in=staff_qs) | Q(staff__isnull=True))
    if staff:
        tickets = tickets.filter(staff=staff)
    form = None
    if request.method == "POST":
        initial_staff = staff or staff_qs.filter(user=request.user).first()
        form = FaultTicketForm(request.POST, staff_queryset=staff_qs)
        if form.is_valid():
            ticket = form.save(commit=False)
            if request.user.has_role(RoleAssignment.STAFF) and initial_staff:
                ticket.staff = initial_staff
            ticket.save()
            log_event(request.user, "ticket.created", ticket, {"priority": ticket.priority})
            messages.success(request, f"Ticket {ticket.ticket_no} logged.")
            return redirect("ticket_list")
    else:
        initial_staff = staff or staff_qs.filter(user=request.user).first()
        form = FaultTicketForm(staff_queryset=staff_qs, initial={"staff": initial_staff})
    context = {
        "staff": staff,
        "staff_options": staff_qs,
        "tickets": tickets[:80],
        "form": form,
        "counts": {
            "open": tickets.filter(status__in=[FaultTicket.OPEN, FaultTicket.IN_PROGRESS]).count(),
            "resolved": tickets.filter(status__in=[FaultTicket.RESOLVED, FaultTicket.CLOSED]).count(),
        },
        "active_department": staff.department.code if staff else "",
    }
    return render(request, "tasks/tickets.html", context)


@login_required
@require_POST
def ticket_resolve(request, pk):
    ticket = get_object_or_404(FaultTicket.objects.select_related("staff__user"), pk=pk)
    if not _can_manage(request.user, ticket.staff):
        raise PermissionDenied("You cannot resolve this ticket.")
    ticket.status = FaultTicket.RESOLVED
    ticket.resolved_at = timezone.now()
    ticket.resolution_notes = (request.POST.get("resolution_notes") or "").strip()
    ticket.save()
    log_event(request.user, "ticket.resolved", ticket, {"hours": ticket.resolution_hours})
    messages.success(request, f"Ticket {ticket.ticket_no} resolved.")
    return redirect(request.META.get("HTTP_REFERER") or "ticket_list")
