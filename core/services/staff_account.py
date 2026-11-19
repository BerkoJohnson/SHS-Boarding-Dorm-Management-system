"""Services for staff account administration and password lifecycle management."""
import logging
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from core.models import ConfigurationAuditLog, SchoolConfiguration

logger = logging.getLogger(__name__)


def generate_staff_password_reset_url(request, user) -> str:
    """Generate a secure, single-use, time-limited password reset link."""
    uidb64 = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    reset_path = reverse("core:password_reset_confirm", kwargs={"uidb64": uidb64, "token": token})
    return request.build_absolute_uri(reset_path)


def send_staff_password_reset_email(request, user, actor=None) -> str:
    """
    Send a secure password reset link to a staff member's email address.

    Args:
        request: The current HttpRequest (used to construct absolute URLs).
        user: The User instance requesting or receiving the reset.
        actor: The User instance performing the admin action (defaults to request.user).

    Returns:
        The generated reset URL.

    Raises:
        ValueError: If user has no valid email address.
    """
    if not user.email:
        raise ValueError(f"Staff member {user.username} does not have an email address configured.")

    reset_url = generate_staff_password_reset_url(request, user)
    school_config = SchoolConfiguration.get_solo()
    school_name = (school_config.name if school_config else "") or "Eden High School"

    timeout_seconds = getattr(settings, "PASSWORD_RESET_TIMEOUT", 86400)
    expiry_hours = max(1, timeout_seconds // 3600)

    context = {
        "user": user,
        "reset_url": reset_url,
        "school_name": school_name,
        "expiry_hours": expiry_hours,
        "actor": actor or getattr(request, "user", None),
    }

    subject = f"[{school_name}] Password Reset Link for Your Staff Account"
    text_content = render_to_string("emails/staff_password_reset.txt", context)
    html_content = render_to_string("emails/staff_password_reset.html", context)

    sender = getattr(settings, "DEFAULT_FROM_EMAIL", "no-reply@localhost") or "no-reply@localhost"

    message = EmailMultiAlternatives(
        subject=subject,
        body=text_content,
        from_email=sender,
        to=[user.email],
    )
    message.attach_alternative(html_content, "text/html")
    message.send(fail_silently=False)

    actor_user = actor if (actor and actor.is_authenticated) else (
        request.user if (hasattr(request, "user") and request.user.is_authenticated) else None
    )

    ConfigurationAuditLog.objects.create(
        actor=actor_user,
        event=ConfigurationAuditLog.Event.STAFF_ROLE_CHANGED,
        description=f"Password reset link emailed to {user.get_full_name() or user.username} ({user.email}).",
        details={
            "user_id": str(user.pk),
            "email": user.email,
            "action": "password_reset_sent",
            "expiry_hours": expiry_hours,
        },
    )

    logger.info("Password reset email sent to staff member pk=%s email=%s", user.pk, user.email)
    return reset_url
