"""Root URL configuration.

``/admin/`` is intentionally absent: only the three role-based admin sites
exist, and they are mounted before the broader area includes.
"""
from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path

from admin_sites import creator_admin_site, reviewer_admin_site, student_admin_site
from content.views import media_file

urlpatterns = [
    # Admin sites first (fixed paths, more specific than the area includes).
    path("reviewer/admin/", reviewer_admin_site.urls),
    path("student/admin/", student_admin_site.urls),
    path("creator/admin/", creator_admin_site.urls),
    # Reviewer area
    path("reviewer/", include("reviews.urls")),
    path("reviewer/", include("accounts.urls_reviewer")),
    path("professor/", include("accounts.urls_professor")),
    # Student area
    path("student/", include("accounts.urls_student")),
    path("student/", include("services.urls")),
    # Content-creator area
    path("creator/", include("accounts.urls_creator")),
    # Uploaded files. Caddy proxies everything but /assets/* to this app.
    path("media/<path:path>", media_file, name="media"),
    # Public authenticated profile & unified logout
    path("", include("accounts.urls_public")),
    # Support ticketing page, live chat API and support-agent portal.
    path("", include("support.urls")),
    # Public site (landing page + editable pages) last, so it never shadows
    # the fixed areas above.
    path("", include("content.urls")),
]

# Local runserver has no Caddy. static() adds no routes when DEBUG is off.
urlpatterns += static("/assets/", document_root=settings.BASE_DIR.parent / "conference-root" / "assets")
