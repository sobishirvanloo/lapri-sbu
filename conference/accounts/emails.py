"""Transactional email helpers (password-setup links)."""
import logging

from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from audit.models import AuditLog
from audit.utils import log_event

logger = logging.getLogger(__name__)


def send_password_setup_email(user, *, area="reviewer", request=None):
    """Send a Django token-based password setup link.

    Uses ``default_token_generator`` so the link behaves exactly like the
    built-in password reset flow, but works for accounts created without a
    usable password.
    """
    if not user.email:
        return False

    uidb64 = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)

    if area == "student":
        url_name = "student:password_reset_confirm"
    elif area == "professor":
        url_name = "professor:password_reset_confirm"
    elif area == "creator":
        url_name = "creator:password_reset_confirm"
    else:
        url_name = "professor:password_reset_confirm"

    path = reverse(url_name, kwargs={"uidb64": uidb64, "token": token})
    link = f"https://{settings.CONFERENCE_HOST}{path}"

    context = {
        "user": user,
        "area": area,
        "link": link,
        "conference_title": settings.CONFERENCE_TITLE,
        "site_host": settings.CONFERENCE_HOST,
    }
    subject = render_to_string(
        "auth/password_setup_subject.txt", context
    ).strip()
    body = render_to_string("auth/password_setup_email.txt", context)

    send_mail(
        subject=subject,
        message=body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=False,
    )
    log_event(
        event=AuditLog.Event.PASSWORD_SETUP_SENT,
        area=area,
        user=request.user if request and request.user.is_authenticated else None,
        request=request,
        username_attempted=user.get_username(),
        object_repr=str(user),
        details={"target_user": user.get_username()},
    )
    return True
