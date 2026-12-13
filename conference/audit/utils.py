"""Client IP resolution and audit logging helpers."""
import ipaddress
import logging

from django.conf import settings

logger = logging.getLogger(__name__)

_TRUSTED_CACHE = None


def _trusted_networks():
    global _TRUSTED_CACHE
    if _TRUSTED_CACHE is None:
        nets = []
        for item in getattr(settings, "TRUSTED_PROXY_CIDRS", []):
            try:
                nets.append(ipaddress.ip_network(item, strict=False))
            except ValueError:
                logger.warning("ignoring invalid CONF_TRUSTED_PROXY_CIDRS entry: %s", item)
        _TRUSTED_CACHE = nets
    return _TRUSTED_CACHE


def _is_trusted(value):
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return False
    return any(address in net for net in _trusted_networks())


def get_client_ip(request):
    """Return the real client IP.

    ``X-Forwarded-For`` is honoured ONLY when the direct peer (REMOTE_ADDR)
    is a trusted proxy; otherwise the header is ignored completely.
    """
    if request is None:
        return None

    remote = (request.META.get("REMOTE_ADDR") or "").strip()
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")

    if forwarded and _is_trusted(remote):
        candidate = forwarded.split(",")[0].strip()
        try:
            return str(ipaddress.ip_address(candidate))
        except ValueError:
            logger.warning("invalid X-Forwarded-For value: %r", candidate)

    try:
        return str(ipaddress.ip_address(remote))
    except ValueError:
        return None


def get_user_agent(request):
    if request is None:
        return ""
    return (request.META.get("HTTP_USER_AGENT") or "")[:300]


def area_for_path(path):
    if path.startswith("/professor/"):
        return "professor"
    if path.startswith("/student/"):
        return "student"
    if path.startswith("/reviewer/"):
        return "reviewer"
    if path.startswith("/creator/"):
        return "creator"
    return "system"


def area_for_request(request, user=None):
    # A single reviewer can sign in and out through different portals.
    area = area_for_path(getattr(request, "path", "") or "")
    if area != "system":
        return area
    if getattr(user, "role", "") == "professor":
        return "professor"
    if user is not None and getattr(user, "role", "") in {"student", "student_admin"}:
        return "student"
    if user is not None and getattr(user, "role", "") in {"reviewer", "reviewer_admin"}:
        return "reviewer"
    if user is not None and getattr(user, "role", "") == "creator_admin":
        return "creator"
    return area


def log_event(
    *,
    event,
    area="system",
    user=None,
    request=None,
    username_attempted="",
    object_repr="",
    details=None,
):
    """Create an AuditLog row. Never pass passwords or session ids here."""
    from audit.models import AuditLog

    if user is not None and not getattr(user, "pk", None):
        user = None

    try:
        entry = AuditLog.objects.create(
            area=area,
            user=user,
            username_attempted=(username_attempted or "")[:150],
            event=event,
            ip=get_client_ip(request),
            user_agent=get_user_agent(request),
            object_repr=(object_repr or "")[:300],
            details=details or {},
        )
    except Exception:  # pragma: no cover - audit must never break a request
        logger.exception("failed to write audit log for event %s", event)
        return None
    return entry
