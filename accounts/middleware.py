from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.shortcuts import redirect
from django.urls import reverse


class NitpDomainMiddleware:
    """Defence in depth: reject sessions for any non-institutional identity."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            email = (user.email or "").lower()
            if not email.endswith(f"@{settings.NITP_EMAIL_DOMAIN.lower()}"):
                logout(request)
                messages.error(request, "Only NIT Patna accounts may access the APAR Portal.")
                return redirect(reverse("account_login"))
        return self.get_response(request)
