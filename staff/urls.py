from django.urls import path

from . import views

urlpatterns = [
    path("", views.staff_list, name="staff_list"),
    path("<int:pk>/", views.staff_detail, name="staff_detail"),
    path("<int:pk>/edit/", views.staff_edit, name="staff_edit"),
    path("<int:pk>/apar/start/", views.apar_start, name="apar_start"),
    path("apar/<int:apar_id>/rate/", views.rating_workspace, name="rating_workspace"),
    path(
        "apar/<int:apar_id>/rate/<slug:param_code>/",
        views.rating_parameter,
        name="rating_parameter",
    ),
    path(
        "apar/<int:apar_id>/rate/<slug:param_code>/save/",
        views.rating_save,
        name="rating_save",
    ),
    path("apar/<int:apar_id>/submit/", views.apar_submit, name="apar_submit"),
    path("apar/<int:apar_id>/ratings/", views.ratings_summary, name="ratings_summary"),
]
