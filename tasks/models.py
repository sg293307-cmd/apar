from django.conf import settings
from django.db import models
from django.utils import timezone
from simple_history.models import HistoricalRecords


class Task(models.Model):
    ASSIGNED = "ASSIGNED"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"
    STATUS_CHOICES = [
        (ASSIGNED, "Assigned"),
        (IN_PROGRESS, "In progress"),
        (COMPLETED, "Completed"),
        (CANCELLED, "Cancelled"),
    ]
    PRIORITY_CHOICES = [("LOW", "Low"), ("NORMAL", "Normal"), ("HIGH", "High")]

    staff = models.ForeignKey("staff.StaffProfile", on_delete=models.CASCADE, related_name="tasks")
    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    category = models.CharField(max_length=80, blank=True)
    priority = models.CharField(max_length=8, choices=PRIORITY_CHOICES, default="NORMAL")
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="tasks_assigned"
    )
    assigned_on = models.DateField(default=timezone.localdate)
    due_on = models.DateField(null=True, blank=True)
    completed_on = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=ASSIGNED)
    review_note = models.CharField(max_length=240, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    history = HistoricalRecords()

    class Meta:
        ordering = ["-assigned_on", "-id"]

    def __str__(self):
        return self.title

    @property
    def is_complete(self):
        return self.status == self.COMPLETED

    @property
    def is_overdue(self):
        return bool(self.due_on and not self.is_complete and self.due_on < timezone.localdate())

    @property
    def on_time(self):
        return bool(self.is_complete and self.completed_on and self.due_on and self.completed_on <= self.due_on)


class AttendanceRecord(models.Model):
    PRESENT = "PRESENT"
    ABSENT = "ABSENT"
    LEAVE = "LEAVE"
    LATE = "LATE"
    HALF_DAY = "HALF_DAY"
    STATUS_CHOICES = [
        (PRESENT, "Present"),
        (ABSENT, "Absent"),
        (LEAVE, "Leave"),
        (LATE, "Late"),
        (HALF_DAY, "Half day"),
    ]

    staff = models.ForeignKey("staff.StaffProfile", on_delete=models.CASCADE, related_name="attendance")
    date = models.DateField()
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=PRESENT)
    minutes_late = models.PositiveSmallIntegerField(default=0)
    remarks = models.CharField(max_length=160, blank=True)
    source = models.CharField(max_length=40, default="manual")
    created_at = models.DateTimeField(auto_now_add=True)
    history = HistoricalRecords()

    class Meta:
        ordering = ["-date"]
        constraints = [
            models.UniqueConstraint(fields=["staff", "date"], name="uniq_attendance_staff_date")
        ]

    def __str__(self):
        return f"{self.staff} · {self.date} · {self.get_status_display()}"


class FaultTicket(models.Model):
    OPEN = "OPEN"
    IN_PROGRESS = "IN_PROGRESS"
    RESOLVED = "RESOLVED"
    CLOSED = "CLOSED"
    STATUS_CHOICES = [
        (OPEN, "Open"),
        (IN_PROGRESS, "In progress"),
        (RESOLVED, "Resolved"),
        (CLOSED, "Closed"),
    ]
    PRIORITY_CHOICES = [("LOW", "Low"), ("NORMAL", "Normal"), ("HIGH", "High"), ("URGENT", "Urgent")]

    ticket_no = models.CharField(max_length=24, unique=True, blank=True)
    staff = models.ForeignKey(
        "staff.StaffProfile", on_delete=models.SET_NULL, null=True, blank=True, related_name="tickets"
    )
    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    category = models.CharField(max_length=80, default="Lab equipment")
    reported_by = models.CharField(max_length=120, blank=True, help_text="Name or roll number of the reporter.")
    priority = models.CharField(max_length=8, choices=PRIORITY_CHOICES, default="NORMAL")
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=OPEN)
    opened_at = models.DateTimeField(default=timezone.now)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolution_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    history = HistoricalRecords()

    class Meta:
        ordering = ["-opened_at"]

    def __str__(self):
        return f"{self.ticket_no} — {self.title}"

    def save(self, *args, **kwargs):
        if not self.ticket_no:
            prefix = timezone.localdate().strftime("NITP-%Y%m-")
            last = (
                FaultTicket.objects.filter(ticket_no__startswith=prefix)
                .order_by("-ticket_no")
                .values_list("ticket_no", flat=True)
                .first()
            )
            sequence = int(last.split("-")[-1]) + 1 if last else 1
            self.ticket_no = f"{prefix}{sequence:04d}"
        if self.status in {self.RESOLVED, self.CLOSED} and not self.resolved_at:
            self.resolved_at = timezone.now()
        if self.status in {self.OPEN, self.IN_PROGRESS}:
            self.resolved_at = None
        super().save(*args, **kwargs)

    @property
    def resolution_hours(self):
        if not self.resolved_at:
            return None
        return round((self.resolved_at - self.opened_at).total_seconds() / 3600, 1)

    @property
    def is_open(self):
        return self.status in {self.OPEN, self.IN_PROGRESS}
