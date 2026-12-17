"""Template context shared by every page (including the admin sites)."""
from django.conf import settings
from django.db.utils import OperationalError, ProgrammingError

from content.models import ChatWidgetSettings


def _load_chat_settings():
    try:
        return ChatWidgetSettings.load()
    except (OperationalError, ProgrammingError):
        return ChatWidgetSettings()


def site(request):
    return {
        "CONFERENCE_TITLE": settings.CONFERENCE_TITLE,
        "CONFERENCE_SHORT_TITLE": settings.CONFERENCE_SHORT_TITLE,
        "CONFERENCE_HOST": settings.CONFERENCE_HOST,
        "chat_settings": _load_chat_settings(),
    }
