from functools import wraps

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect


def role_required(*roles):
    def decorator(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect("account_login")
            if request.user.is_superuser or request.user.has_role(*roles):
                return view(request, *args, **kwargs)
            raise PermissionDenied("Your role does not allow this action.")
        return wrapped
    return decorator


def admin_required(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect("account_login")
        if request.user.is_admin:
            return view(request, *args, **kwargs)
        raise PermissionDenied("Administrator access is required.")
    return wrapped


def officer_required(view):
    from .models import RoleAssignment

    return role_required(RoleAssignment.REPORTING, RoleAssignment.REVIEWING)(view)
