"""Reusable behaviour for the role-based admin sites."""
import csv
import json

from django.contrib import admin, messages
from django.http import HttpResponse

from audit.models import AuditLog
from audit.utils import log_event


def _value(obj, accessor):
    if callable(accessor):
        return accessor(obj)
    value = getattr(obj, accessor, "")
    return value() if callable(value) else value


class AuditAdminMixin:
    """Log every add/change/delete performed through the admin site."""

    def _audit(self, request, event, obj, details=None):
        log_event(
            event=event,
            area=getattr(self.admin_site, "area", "system"),
            user=request.user,
            request=request,
            object_repr=str(obj),
            details=details or {},
        )

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        self._audit(
            request,
            AuditLog.Event.ADMIN_CHANGE if change else AuditLog.Event.ADMIN_ADD,
            obj,
            {"changed_fields": list(getattr(form, "changed_data", []))},
        )

    def delete_model(self, request, obj):
        representation = str(obj)
        super().delete_model(request, obj)
        self._audit(request, AuditLog.Event.ADMIN_DELETE, representation)

    def delete_queryset(self, request, queryset):
        representations = [str(obj) for obj in queryset]
        super().delete_queryset(request, queryset)
        self._audit(
            request,
            AuditLog.Event.ADMIN_DELETE,
            f"{len(representations)} objects",
            {"objects": representations[:100]},
        )


class CsvExportMixin:
    """Adds an "export the current filtered queryset to CSV" action."""

    # list of (header, attribute-name-or-callable)
    csv_columns = ()
    csv_filename = "export.csv"

    @admin.action(description="خروجی CSV از ردیف‌های فیلترشده")
    def export_csv(self, request, queryset):
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="{self.csv_filename}"'
        response.write("\ufeff")  # BOM so Excel opens UTF-8 correctly

        writer = csv.writer(response)
        writer.writerow([header for header, _ in self.csv_columns])
        count = 0
        for obj in queryset:
            writer.writerow([_value(obj, accessor) for _, accessor in self.csv_columns])
            count += 1

        log_event(
            event=AuditLog.Event.EXPORT,
            area=getattr(self.admin_site, "area", "system"),
            user=request.user,
            request=request,
            object_repr=self.model._meta.verbose_name_plural,
            details={"format": "csv", "rows": count},
        )
        self.message_user(
            request, f"{count} ردیف به CSV خروجی داده شد.", messages.SUCCESS
        )
        return response


class ReadOnlyAuditAdmin(CsvExportMixin, admin.ModelAdmin):
    """Read-only AuditLog admin: no add / change / delete anywhere."""

    area = "system"
    list_display = (
        "created_at_jalali",
        "event",
        "area",
        "user",
        "username_attempted",
        "ip",
        "object_repr",
    )
    list_filter = ("area", "event", "created_at")
    search_fields = ("username_attempted", "ip", "object_repr", "user__username")
    date_hierarchy = "created_at"
    list_per_page = 50
    actions = ("export_csv",)
    csv_columns = (
        ("زمان", "created_at"),
        ("رویداد", "get_event_display"),
        ("بخش", "get_area_display"),
        ("کاربر", lambda o: o.user.get_username() if o.user else ""),
        ("نام کاربری تلاش‌شده", "username_attempted"),
        ("IP", "ip"),
        ("موضوع", "object_repr"),
        ("جزئیات", lambda o: json.dumps(o.details, ensure_ascii=False)),
    )
    csv_filename = "audit-log.csv"

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        if request.user.is_superuser:
            # The superadmin sees every area's audit trail on either site.
            return queryset
        return queryset.filter(area=self.area)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.display(description="زمان", ordering="created_at")
    def created_at_jalali(self, obj):
        from accounts.templatetags.fa import jdate

        return jdate(obj.created_at)

    def changelist_view(self, request, extra_context=None):
        # Audit rows must never be editable through the bulk-action endpoint.
        request._audit_readonly = True
        return super().changelist_view(request, extra_context=extra_context)

