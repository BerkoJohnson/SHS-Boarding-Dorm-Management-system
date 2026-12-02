from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.http import HttpResponseForbidden
from django.urls import reverse
from django_pgschemas.schema import get_current_schema

PLATFORM_ROLES = (
    "platform_owner",
    "platform_billing",
    "platform_support",
)


def _assert_public_platform_request(request):
    if (
        getattr(request, "tenant", None) is not None
        or getattr(request, "is_public_website", False)
        or get_current_schema().schema_name != "public"
    ):
        raise PermissionDenied


def _is_platform_operator(user):
    return bool(
        user.is_authenticated
        and (
            user.is_superuser
            or user.groups.filter(name__in=PLATFORM_ROLES).exists()
        )
    )


def platform_required(view_func):
    @wraps(view_func)
    def wrapped(request, *args, **kwargs):
        _assert_public_platform_request(request)
        user = getattr(request, "user", None)
        if not user or not user.is_authenticated:
            return redirect_to_login(
                request.get_full_path(), reverse("platform_console:login")
            )
        if not _is_platform_operator(user):
            return HttpResponseForbidden("Platform operator access required.")
        return view_func(request, *args, **kwargs)

    return wrapped


def platform_role_required(*roles):
    allowed_roles = frozenset(roles)
    if not allowed_roles or not allowed_roles.issubset(PLATFORM_ROLES):
        raise ValueError("Provide one or more valid platform role names.")

    def decorator(view_func):
        @wraps(view_func)
        def wrapped(request, *args, **kwargs):
            _assert_public_platform_request(request)
            user = getattr(request, "user", None)
            if not user or not user.is_authenticated:
                return redirect_to_login(
                    request.get_full_path(), reverse("platform_console:login")
                )
            if not user.is_superuser and not user.groups.filter(
                name__in=allowed_roles
            ).exists():
                return HttpResponseForbidden("Platform role access required.")
            return view_func(request, *args, **kwargs)

        return wrapped

    return decorator


def is_platform_operator(user):
    return _is_platform_operator(user)
