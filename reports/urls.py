from django.urls import path

from . import views

urlpatterns = [
    path("", views.reports_list, name="reports_list"),
    path("<int:pk>/", views.report_preview, name="report_preview"),
    path("<int:pk>/pdf/", views.report_pdf, name="report_pdf"),
    path("<int:pk>/review/", views.review_apar, name="review_apar"),
    path("<int:pk>/finalize/", views.finalize_apar, name="finalize_apar"),
    path("<int:pk>/remarks/", views.staff_remarks, name="staff_remarks"),
    path("<int:pk>/history/", views.report_history, name="report_history"),
]
