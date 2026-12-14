"""allauth adapters enforcing the @nitp.ac.in boundary server-side."""

from django.conf import settings
from django.core.exceptions import ValidationError

from allauth.account.adapter import DefaultAccountAdapter
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter


def email_is_allowed(email: str) -> bool:
    if not email or "@" not in email:
        return False
    domain = email.rsplit("@", 1)[1].lower().strip()
    return domain == settings.NITP_EMAIL_DOMAIN.lower()


class PortalAccountAdapter(DefaultAccountAdapter):
    """Only institutional addresses may create or clean an account."""

    def clean_email(self, email):
        email = super().clean_email(email)
        if not email_is_allowed(email):
            raise ValidationError(
                f"APAR Portal is restricted to @{settings.NITP_EMAIL_DOMAIN} accounts."
            )
        return email.lower()

    def is_open_for_signup(self, request):
        # Public sign-up is closed. Accounts are provisioned by an administrator
        # (or by SSO first sign-in, which still needs a role to see anything).
        return False

    def save_user(self, request, user, form, commit=True):
        user = super().save_user(request, user, form, commit=False)
        user.email = user.email.lower()
        if commit:
            user.save()
        return user


class PortalSocialAccountAdapter(DefaultSocialAccountAdapter):
    def _guard(self, sociallogin):
        email = (sociallogin.account.extra_data or {}).get("email") or ""
        if not email_is_allowed(email):
            raise ValidationError(
                f"Sign-in is limited to @{settings.NITP_EMAIL_DOMAIN} Google/Microsoft accounts."
            )
        # Google Workspace domain claim, when present, must match too.
        hd = (sociallogin.account.extra_data or {}).get("hd")
        if hd and hd.lower() != settings.NITP_EMAIL_DOMAIN.lower():
            raise ValidationError("The selected Google Workspace organisation is not NIT Patna.")

    def pre_social_login(self, request, sociallogin):
        self._guard(sociallogin)
        return super().pre_social_login(request, sociallogin)

    def is_open_for_signup(self, request, sociallogin):
        self._guard(sociallogin)
        return True

    def populate_user(self, request, sociallogin, data):
        user = super().populate_user(request, sociallogin, data)
        extra = sociallogin.account.extra_data or {}
        user.first_name = user.first_name or data.get("first_name") or extra.get("given_name", "")
        user.last_name = user.last_name or data.get("last_name") or extra.get("surname", "")
        user.email = (user.email or data.get("email", "")).lower()
        return user
