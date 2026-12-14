from django.urls import path

from . import views

urlpatterns = [
    path("", views.settings_home, name="settings_home"),
    path("thresholds/", views.save_thresholds, name="settings_thresholds"),
    path("year/", views.save_year, name="settings_year"),
    path("year/<int:pk>/activate/", views.activate_year, name="settings_year_activate"),
    path("weights/", views.save_weights, name="settings_weights"),
    path("roles/add/", views.add_role, name="settings_role_add"),
    path("roles/<int:pk>/toggle/", views.toggle_role, name="settings_role_toggle"),
    path("departments/add/", views.add_department, name="settings_department_add"),
]
