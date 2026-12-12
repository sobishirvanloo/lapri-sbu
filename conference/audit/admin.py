"""AuditLog admin: read-only, area-scoped, registered on both sites."""
from django.contrib import admin

from admin_sites import reviewer_admin_site, student_admin_site
from audit.admin_mixins import ReadOnlyAuditAdmin
from audit.models import AuditLog


class BaseAuditLogAdmin(ReadOnlyAuditAdmin):
    list_filter = ("area", "event", "user", "created_at", "ip")


@admin.register(AuditLog, site=reviewer_admin_site)
class ReviewerAuditLogAdmin(BaseAuditLogAdmin):
    area = "reviewer"
    csv_filename = "audit-reviewer.csv"


@admin.register(AuditLog, site=student_admin_site)
class StudentAuditLogAdmin(BaseAuditLogAdmin):
    area = "student"
    csv_filename = "audit-student.csv"
