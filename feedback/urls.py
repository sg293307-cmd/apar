from django.urls import path

from . import views

urlpatterns = [
    path("", views.feedback_list, name="feedback_list"),
    path("<int:pk>/", views.feedback_detail, name="feedback_detail"),
    path("<int:pk>/tokens/", views.generate_tokens, name="feedback_generate_tokens"),
    path("qr/<uuid:token>/", views.token_qr, name="feedback_qr"),
    path("f/<uuid:token>/", views.public_form, name="feedback_public"),
    path("f/<uuid:token>/submit/", views.public_submit, name="feedback_public_submit"),
    path("thanks/", views.thanks, name="feedback_thanks"),
]
