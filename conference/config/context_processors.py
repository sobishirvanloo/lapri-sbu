"""Template context shared by every page (including the admin sites)."""
from django.conf import settings


def site(request):
    return {
        "CONFERENCE_TITLE": settings.CONFERENCE_TITLE,
        "CONFERENCE_SHORT_TITLE": settings.CONFERENCE_SHORT_TITLE,
        "CONFERENCE_HOST": settings.CONFERENCE_HOST,
    }
