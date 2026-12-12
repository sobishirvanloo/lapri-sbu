"""Signal receivers that feed the audit log."""
import logging

from django.contrib.auth.signals import (
    user_logged_in,
    user_logged_out,
    user_login_failed,
)
from django.dispatch import receiver

from audit.models import AuditLog
from audit.utils import area_for_request, log_event

logger = logging.getLogger(__name__)


@receiver(user_logged_in)
def on_user_logged_in(sender, request, user, **kwargs):
    log_event(
        event=AuditLog.Event.LOGIN_SUCCESS,
        area=area_for_request(request, user),
        user=user,
        request=request,
        username_attempted=user.get_username(),
    )


@receiver(user_login_failed)
def on_user_login_failed(sender, credentials, request=None, **kwargs):
    username = ""
    if isinstance(credentials, dict):
        username = credentials.get("username") or ""
    log_event(
        event=AuditLog.Event.LOGIN_FAILED,
        area=area_for_request(request),
        request=request,
        username_attempted=str(username),
    )


@receiver(user_logged_out)
def on_user_logged_out(sender, request, user, **kwargs):
    if user is None:
        return
    log_event(
        event=AuditLog.Event.LOGOUT,
        area=area_for_request(request, user),
        user=user,
        request=request,
        username_attempted=user.get_username(),
    )


def connect_axes_signals():
    """django-axes emits ``user_locked_out`` when a lockout threshold is hit."""
    try:
        from axes.signals import user_locked_out
    except Exception:  # pragma: no cover - older axes
        return

    @receiver(user_locked_out, dispatch_uid="audit_lockout", weak=False)
    def on_user_locked_out(sender, request, username, ip_address, **kwargs):
        log_event(
            event=AuditLog.Event.LOCKOUT,
            area=area_for_request(request),
            request=request,
            username_attempted=str(username or ""),
            details={"ip_from_axes": ip_address},
        )
