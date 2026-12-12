"""Root URL configuration.

``/admin/`` is intentionally absent: only the two role-based admin sites
exist, and they are mounted before the broader area includes.
"""
from django.urls import include, path

from admin_sites import reviewer_admin_site, student_admin_site


urlpatterns = [
    # Admin sites first (fixed paths, more specific than the area includes).
    path("reviewer/admin/", reviewer_admin_site.urls),
    path("student/admin/", student_admin_site.urls),
    # Reviewer area
    path("reviewer/", include("reviews.urls")),
    path("reviewer/", include("accounts.urls_reviewer")),
    # Student area
    path("student/", include("accounts.urls_student")),
    path("student/", include("services.urls")),
]
