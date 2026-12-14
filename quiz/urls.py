from django.urls import path

from . import views

urlpatterns = [
    path("", views.quiz_list, name="quiz_list"),
    path("<int:pk>/", views.quiz_take, name="quiz_take"),
    path("attempt/<int:pk>/", views.attempt_result, name="quiz_attempt"),
]
