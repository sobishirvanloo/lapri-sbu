"""Content administration for the ``creator_admin`` panel."""
from typing import ClassVar

from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.urls import path, reverse
from django.utils.html import format_html

from admin_sites import creator_admin_site, student_admin_site
from audit.admin_mixins import AuditAdminMixin, CsvExportMixin
from content.models import (
    ImportantDate,
    Page,
    ProgramBlock,
    SiteFile,
    SiteSettings,
    Topic,
    YaldaEntry,
    YaldaSection,
    YaldaSignup,
    YaldaWinner,
)


@admin.register(ProgramBlock, site=creator_admin_site)
class ProgramBlockAdmin(AuditAdminMixin, admin.ModelAdmin):
    list_display = ('slot', 'title', 'is_published')
    readonly_fields = ('slot',)
    list_editable = ('is_published',)

    def get_exclude(self, request, obj=None):
        return () if obj and obj.slot == 'yalda' else ('yalda_mobile',)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(YaldaEntry, site=creator_admin_site)
class YaldaEntryAdmin(AuditAdminMixin, admin.ModelAdmin):
    list_display = ('title', 'section', 'created_at', 'is_visible')
    list_filter = ('section', 'is_visible')
    readonly_fields = ('title', 'section', 'organization', 'description', 'preview')
    fields = (*readonly_fields, 'is_visible')

    @admin.display(description='تصویر')
    def preview(self, obj):
        return format_html('<img src="{}" width="280" alt="">', obj.image.url)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(YaldaSignup, site=student_admin_site)
class YaldaSignupAdmin(admin.ModelAdmin):
    list_display = ('name', 'university', 'level', 'contact', 'created_at')
    fields = list_display

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class YaldaWinnerInline(admin.StackedInline):
    model = YaldaWinner
    extra = 0
    max_num = 3


@admin.register(YaldaSection, site=creator_admin_site)
class YaldaSectionAdmin(AuditAdminMixin, admin.ModelAdmin):
    list_display = ('key', 'title', 'is_published')
    readonly_fields = ('key',)
    inlines = (YaldaWinnerInline,)

    def get_exclude(self, request, obj=None):
        if obj and obj.key == 'innovation':
            return ('poster', 'submissions_open', 'voting_open')
        if obj and obj.key == 'chess':
            return ('poster', 'voting_open')
        return ()

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class SiteSettingsAdmin(AuditAdminMixin, admin.ModelAdmin):
    fieldsets = (
        (
            "هویت سایت",
            {"fields": ("site_title", "short_title", "meta_description")},
        ),
        (
            "بخش معرفی (Hero)",
            {
                "fields": (
                    "hero_eyebrow",
                    "background",
                    "hero_title",
                    "hero_subtitle",
                    "hero_lead",
                    "venue",
                    "event_date_text",
                )
            },
        ),
        (
            "دربارهٔ کنفرانس",
            {"fields": ("about_kicker", "about_title", "about_body")},
        ),
        (
            "محورهای علمی",
            {"fields": ("topics_kicker", "topics_title", "topics_lead")},
        ),
        (
            "تاریخ‌های مهم",
            {"fields": ("dates_kicker", "dates_title", "dates_lead")},
        ),
        (
            "پانوشت و تماس",
            {
                "fields": (
                    "footer_text",
                    "footer_note",
                    "contact_email",
                    "contact_phone",
                )
            },
        ),
    )
    readonly_fields = ("updated_at",)

    def has_add_permission(self, request):
        return not SiteSettings.objects.exists() and super().has_add_permission(
            request
        )

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        # A singleton model has no useful list; land on the edit form directly.
        obj = SiteSettings.load()
        extra_context = extra_context or {}
        extra_context["title"] = "تنظیمات سایت"
        from django.shortcuts import redirect

        return redirect(
            reverse("creator_admin:content_sitesettings_change", args=[obj.pk])
        )


class OrderedPublishAdmin(AuditAdminMixin, CsvExportMixin, admin.ModelAdmin):
    list_editable = ("order", "is_published")
    list_display_links = ("title",)
    ordering = ("order", "pk")


@admin.register(ImportantDate, site=creator_admin_site)
class ImportantDateAdmin(OrderedPublishAdmin):
    list_display = ("order", "category", "label", "title", "date_text", "is_published")
    list_filter = ("category", "is_published")
    search_fields = ("title", "date_text", "label")
    list_per_page = 50
    csv_columns = (
        ("برچسب", "label"),
        ("بخش", "get_category_display"),
        ("عنوان", "title"),
        ("زمان", "date_text"),
        ("ترتیب", "order"),
        ("منتشر", lambda o: "بله" if o.is_published else "خیر"),
    )
    csv_filename = "important-dates.csv"


@admin.register(Topic, site=creator_admin_site)
class TopicAdmin(OrderedPublishAdmin):
    list_display = ("order", "title", "icon", "is_published")
    list_filter = ("icon", "is_published")
    search_fields = ("title", "description")
    list_per_page = 50
    csv_columns = (
        ("عنوان", "title"),
        ("نشانک", "get_icon_display"),
        ("توضیح", "description"),
        ("ترتیب", "order"),
        ("منتشر", lambda o: "بله" if o.is_published else "خیر"),
    )
    csv_filename = "topics.csv"


@admin.register(Page, site=creator_admin_site)
class PageAdmin(AuditAdminMixin, CsvExportMixin, admin.ModelAdmin):
    list_display = (
        "order",
        "title",
        "slug",
        "show_in_nav",
        "is_published",
        "updated_at",
        "view_link",
    )
    list_filter = ("is_published", "show_in_nav")
    search_fields = ("title", "slug", "body")
    prepopulated_fields: ClassVar = {"slug": ("title",)}
    list_editable = ("order", "is_published")
    list_display_links = ("title",)
    ordering = ("order", "title")
    list_per_page = 50
    csv_columns = (
        ("عنوان", "title"),
        ("نشانی", "slug"),
        ("در منو", lambda o: "بله" if o.show_in_nav else "خیر"),
        ("منتشر", lambda o: "بله" if o.is_published else "خیر"),
        ("ترتیب", "order"),
    )
    csv_filename = "pages.csv"

    @admin.display(description="مشاهده")
    def view_link(self, obj):
        if not obj.is_published:
            return "—"
        return format_html(
            '<a href="{}" target="_blank" rel="noopener">بازکردن صفحه</a>',
            obj.get_absolute_url(),
        )


@admin.register(SiteFile, site=creator_admin_site)
class SiteFileAdmin(AuditAdminMixin, CsvExportMixin, admin.ModelAdmin):
    list_display = ("title", "filename", "is_public", "uploaded_at", "file_link")
    list_filter = ("is_public", "uploaded_at")
    search_fields = ("title", "description", "file")
    readonly_fields = ("uploaded_at",)
    list_per_page = 50
    csv_columns = (
        ("عنوان", "title"),
        ("فایل", "filename"),
        ("عمومی", lambda o: "بله" if o.is_public else "خیر"),
        ("زمان", "uploaded_at"),
    )
    csv_filename = "site-files.csv"

    def get_urls(self):
        urls = super().get_urls()
        custom = [
            path(
                "<int:pk>/download/",
                self.admin_site.admin_view(self.download_view),
                name="content_sitefile_download",
            ),
        ]
        return custom + urls

    def download_view(self, request, pk):
        """Download any site file (public or private) through the admin.

        ``/media/`` intentionally serves public files only, so private files
        need a staff-only endpoint; otherwise the list would show a link that
        always returns 404.
        """
        if not self.has_view_permission(request):
            raise PermissionDenied
        site_file = get_object_or_404(self.get_queryset(request), pk=pk)
        if not site_file.file:
            raise Http404("فایلی بارگذاری نشده است.")
        return FileResponse(
            site_file.file.open("rb"),
            as_attachment=True,
            filename=site_file.filename,
        )

    @admin.display(description="پیوند فایل")
    def file_link(self, obj):
        if not obj.file:
            return "—"
        return format_html(
            '<a href="{}" target="_blank" rel="noopener">دانلود</a>',
            reverse("creator_admin:content_sitefile_download", args=[obj.pk]),
        )


# Register the singleton after the class so ``admin.site`` sees it once.
creator_admin_site.register(SiteSettings, SiteSettingsAdmin)
