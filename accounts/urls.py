from django.urls import path

from . import views

urlpatterns = [
    path("awaiting-role/", views.awaiting_role, name="awaiting_role"),
    path("health/", views.health, name="health"),
]
