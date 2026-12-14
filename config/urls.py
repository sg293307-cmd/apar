from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from accounts import views as account_views

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("accounts/", include("allauth.urls")),
    path("accounts/demo-login/", account_views.demo_login, name="demo_login"),
    path("auth/", include("accounts.urls")),
    path("", account_views.home, name="home"),
    path("staff/", include("staff.urls")),
    path("evidence/", include("tasks.urls")),
    path("feedback/", include("feedback.urls")),
    path("quiz/", include("quiz.urls")),
    path("reports/", include("reports.urls")),
    path("settings/", include("scoring.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.BASE_DIR / "static")

admin.site.site_header = "APAR Portal administration"
admin.site.site_title = "APAR Portal"
admin.site.index_title = "NIT Patna — Annual Performance Assessment"
