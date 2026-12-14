from django.urls import path

from . import views

urlpatterns = [
    path("", views.evidence_hub, name="evidence_hub"),
    path("attendance/", views.attendance, name="attendance"),
    path("attendance/import/", views.attendance_import, name="attendance_import"),
    path("attendance/sample.csv", views.attendance_sample, name="attendance_sample"),
    path("tasks/", views.task_list, name="task_list"),
    path("tasks/<int:pk>/complete/", views.task_complete, name="task_complete"),
    path("tickets/", views.ticket_list, name="ticket_list"),
    path("tickets/<int:pk>/resolve/", views.ticket_resolve, name="ticket_resolve"),
]
