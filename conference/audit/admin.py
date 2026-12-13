"""AuditLog admin: read-only, area-scoped, registered on every admin site."""
from django.contrib import admin

from admin_sites import creator_admin_site, reviewer_admin_site, student_admin_site
from audit.admin_mixins import ReadOnlyAuditAdmin
from audit.models import AuditLog


class BaseAuditLogAdmin(ReadOnlyAuditAdmin):
    list_filter = (
        "area", "event", ("user", admin.RelatedOnlyFieldListFilter), "created_at", "ip",
    )


@admin.register(AuditLog, site=reviewer_admin_site)
class ReviewerAuditLogAdmin(BaseAuditLogAdmin):
    area = "reviewer"
    csv_filename = "audit-reviewer.csv"


@admin.register(AuditLog, site=student_admin_site)
class StudentAuditLogAdmin(BaseAuditLogAdmin):
    area = "student"
    csv_filename = "audit-student.csv"


@admin.register(AuditLog, site=creator_admin_site)
class CreatorAuditLogAdmin(BaseAuditLogAdmin):
    area = "creator"
    csv_filename = "audit-creator.csv"
