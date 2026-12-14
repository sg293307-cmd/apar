from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import AttendanceRecord, FaultTicket, Task


@admin.register(Task)
class TaskAdmin(SimpleHistoryAdmin):
    list_display = ["title", "staff", "status", "assigned_on", "due_on", "completed_on"]
    list_filter = ["status", "priority", "staff__department"]
    search_fields = ["title", "staff__user__first_name", "staff__user__last_name"]


@admin.register(AttendanceRecord)
class AttendanceRecordAdmin(SimpleHistoryAdmin):
    list_display = ["staff", "date", "status", "minutes_late", "source"]
    list_filter = ["status", "source", "staff__department"]
    date_hierarchy = "date"


@admin.register(FaultTicket)
class FaultTicketAdmin(SimpleHistoryAdmin):
    list_display = ["ticket_no", "title", "staff", "priority", "status", "opened_at", "resolved_at"]
    list_filter = ["status", "priority", "category"]
    search_fields = ["ticket_no", "title", "staff__user__first_name"]
    readonly_fields = ["ticket_no"]
