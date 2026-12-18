"""Template context shared by every page (including the admin sites)."""
from django.conf import settings
from django.db.models import Q
from django.db.utils import OperationalError, ProgrammingError
from django.utils import timezone

from content.models import ChatWidgetSettings, SitePopup


def _load_chat_settings():
    try:
        return ChatWidgetSettings.load()
    except (OperationalError, ProgrammingError):
        return ChatWidgetSettings()


def _current_popup(request):
    # Administration pages must remain usable while an announcement is active.
    if '/admin/' in request.path:
        return None
    now = timezone.now()
    audience = SitePopup.Audience.AUTHENTICATED if request.user.is_authenticated else SitePopup.Audience.GUEST
    try:
        return (SitePopup.objects.filter(is_active=True)
                .filter(Q(starts_at__isnull=True) | Q(starts_at__lte=now))
                .filter(Q(ends_at__isnull=True) | Q(ends_at__gt=now))
                .filter(Q(audience=SitePopup.Audience.ALL) | Q(audience=audience))
                .first())
    except (OperationalError, ProgrammingError):
        return None


def site(request):
    return {
        "CONFERENCE_TITLE": settings.CONFERENCE_TITLE,
        "CONFERENCE_SHORT_TITLE": settings.CONFERENCE_SHORT_TITLE,
        "CONFERENCE_HOST": settings.CONFERENCE_HOST,
        "chat_settings": _load_chat_settings(),
        "site_popup": _current_popup(request),
    }
