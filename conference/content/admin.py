"""Content administration for the ``creator_admin`` panel."""
from typing import ClassVar

from django import forms
from django.contrib import admin, messages
from django.contrib.admin.helpers import ActionForm
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.urls import path, reverse
from django.utils.html import format_html

from admin_sites import creator_admin_site, student_admin_site
from audit.admin_mixins import AuditAdminMixin, CsvExportMixin
from audit.models import AuditLog
from audit.utils import log_event
from content.models import (
    ChatWidgetSettings,
    DayProgramItem,
    ImportantDate,
    MealOption,
    Page,
    ProgramBlock,
    ReviewerBankEntry,
    ReviewerBankField,
    ScientificCommitteeMember,
    SiteFile,
    SiteSettings,
    SitePopup,
    TextGroup,
    Topic,
    YaldaEntry,
    YaldaField,
    YaldaSection,
    YaldaSignup,
    YaldaWinner,
)
from content.yalda_copy import ALL_COPY, AREA_CHOICES, REQUIRED_COPY
from content.yalda_models import FORM_SECTIONS


@admin.register(MealOption, site=creator_admin_site)
class MealOptionAdmin(AuditAdminMixin, admin.ModelAdmin):
    list_display = ('title', 'student_price', 'guest_price', 'sort_order', 'is_active')
    list_filter = ('is_active',)
    search_fields = ('title',)


@admin.register(SitePopup, site=creator_admin_site)
class SitePopupAdmin(AuditAdminMixin, admin.ModelAdmin):
    """Content administrators and the superadmin own the announcement channel."""
    list_display = ('title', 'is_active', 'audience', 'priority', 'starts_at', 'ends_at', 'updated_at')
    list_filter = ('is_active', 'audience')
    search_fields = ('title', 'body')
    list_editable = ('is_active',)
    readonly_fields = ('created_at', 'updated_at')
    fieldsets = (
        ('متن و تصویر', {'fields': ('title', 'eyebrow', 'body', 'image', 'image_alt')}),
        ('دکمه‌ها', {'fields': ('button_label', 'button_url', 'dismiss_label')}),
        ('زمان‌بندی و مخاطبان', {'fields': ('is_active', 'audience', 'starts_at', 'ends_at', 'priority')}),
        ('طراحی پاپ‌آپ', {'fields': ('width', 'background_color', 'text_color', 'accent_color', 'blur_pixels')}),
        ('تاریخچه', {'fields': ('created_at', 'updated_at'), 'classes': ('collapse',)}),
    )


@admin.register(ProgramBlock, site=creator_admin_site)
class ProgramBlockAdmin(AuditAdminMixin, admin.ModelAdmin):
    list_display = ('slot', 'title', 'is_published', 'is_locked')
    readonly_fields = ('slot',)
    list_editable = ('is_published', 'is_locked')

    def get_exclude(self, request, obj=None):
        excluded = []
        if not obj or obj.slot != 'yalda':
            excluded.append('yalda_mobile')
        if not obj or obj.slot not in ('day1', 'day2'):
            excluded.append('poster_image')
        return tuple(excluded)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(DayProgramItem, site=creator_admin_site)
class DayProgramItemAdmin(AuditAdminMixin, CsvExportMixin, admin.ModelAdmin):
    list_display = ('day', 'time_text', 'title', 'detail', 'order', 'is_published')
    list_filter = ('day', 'is_published')
    list_editable = ('time_text', 'order', 'is_published')
    search_fields = ('title', 'detail', 'time_text')
    actions = ('export_csv',)


@admin.register(ScientificCommitteeMember, site=creator_admin_site)
class ScientificCommitteeMemberAdmin(AuditAdminMixin, admin.ModelAdmin):
    list_display = ('name', 'role_title', 'affiliation', 'order', 'is_published')
    list_display_links = ('name',)
    list_editable = ('order', 'is_published')
    ordering = ('order', 'pk')
    search_fields = ('name', 'role_title', 'affiliation')
    list_filter = ('is_published',)
    fields = ('photo', 'name', 'role_title', 'affiliation', 'description', 'order', 'is_published')


MAX_VOTE_DELTA = 1_000_000
_PERSIAN_DIGIT_MAP = str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩', '01234567890123456789')


class VoteAmountActionForm(ActionForm):
    vote_count = forms.CharField(
        label='تعداد رأی:',
        required=False,
        initial='1',
        max_length=10,
        widget=forms.TextInput(attrs={
            'inputmode': 'numeric',
            'style': 'width: 82px; text-align: center;',
            'placeholder': 'تعداد',
            'aria-label': 'تعداد رأی برای افزایش یا کاهش',
        }),
    )


@admin.register(YaldaEntry, site=creator_admin_site)
class YaldaEntryAdmin(AuditAdminMixin, CsvExportMixin, admin.ModelAdmin):
    action_form = VoteAmountActionForm
    list_display = ('photo_thumbnail', 'title', 'photographer', 'uploader_contact', 'section', 'created_at',
                    'moderation_status', 'is_visible', 'current_votes')
    list_filter = ('moderation_status', 'section', 'is_visible')
    readonly_fields = ('title', 'section', 'photographer', 'organization', 'description', 'uploader_contact',
                       'preview', 'current_votes')
    fields = (*readonly_fields, 'moderation_status', 'is_visible')
    search_fields = ('title', 'author_name', 'user__username', 'user__email', 'user__phone')

    def changelist_view(self, request, extra_context=None):
        response = super().changelist_view(request, extra_context=extra_context)
        if not request.user.is_superuser and hasattr(response, 'context_data'):
            form = response.context_data.get('action_form')
            if form is not None and 'vote_count' in form.fields:
                form.fields.pop('vote_count', None)
        return response

    def get_fields(self, request, obj=None):
        fields = list(self.fields)
        if request.user.is_superuser:
            fields.append('vote_adjustment')
        return tuple(fields)

    def get_actions(self, request):
        actions = super().get_actions(request)
        if not request.user.is_superuser:
            actions.pop('increase_votes', None)
            actions.pop('decrease_votes', None)
        if not request.user.is_creator_admin:
            actions.pop('export_csv', None)
            actions.pop('export_pdf', None)
        return actions

    @admin.display(description='تعداد آرا')
    def current_votes(self, obj):
        return max(0, obj.votes.count() + obj.vote_adjustment)

    @admin.display(description='نام عکاس')
    def photographer(self, obj):
        return obj.display_name

    @admin.display(description='اطلاعات ارسال‌کننده')
    def uploader_contact(self, obj):
        user = obj.user
        return format_html('نام: {} {} | نام کاربری: {} | ایمیل: {} | تلفن: {} | مؤسسه: {}',
                           user.first_name, user.last_name, user.username,
                           user.email or '—', user.phone or '—', user.institution or '—')

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('user')
    actions = ('approve_photos', 'reject_photos', 'increase_votes', 'decrease_votes', 'export_csv', 'export_pdf')
    csv_filename = 'yalda-entries.csv'
    pdf_title = 'آثار ارسالی یلدای کوانتومی'

    def get_csv_columns(self, request):
        from accounts.templatetags.fa import jdate

        base = [
            ('بخش', 'section'),
            ('عنوان اثر', 'title'),
            ('نام عکاس', 'display_name'),
            ('سازمان یا رشته', 'organization'),
            ('توضیح', 'description'),
            ('نمایش در گالری', lambda o: 'بله' if o.is_visible and o.moderation_status == YaldaEntry.Moderation.APPROVED else 'خیر'),
            ('وضعیت بررسی', 'get_moderation_status_display'),
            ('زمان ارسال', lambda o: jdate(o.created_at, '%Y/%m/%d')),
        ]
        if request.user.is_superuser:
            base.insert(0, ('نام کاربری', lambda o: o.user.username))
            base.append(('پاسخ‌های سفارشی', 'answer_summary'))
        return tuple(base)

    @admin.display(description='عکس')
    def photo_thumbnail(self, obj):
        change_url = reverse('creator_admin:content_yaldaentry_change', args=[obj.pk])
        return format_html('<a href="{}"><img src="{}" width="86" height="86" style="object-fit:cover" alt="پیش‌نمایش اثر"></a>', change_url, obj.image.url)

    @admin.action(description='تأیید و انتشار عکس‌های انتخاب‌شده')
    def approve_photos(self, request, queryset):
        count = queryset.update(moderation_status=YaldaEntry.Moderation.APPROVED)
        log_event(event=AuditLog.Event.ADMIN_CHANGE, area='creator', user=request.user, request=request,
                  object_repr='تأیید آثار عکاسی', details={'count': count})
        self.message_user(request, f'{count} عکس تأیید شد.', messages.SUCCESS)

    def _parse_vote_count(self, request):
        raw = str(request.POST.get('vote_count', '')).strip()
        if not raw:
            return 1
        normalized = raw.translate(_PERSIAN_DIGIT_MAP)
        if not normalized.isascii() or not normalized.isdecimal():
            return None
        amount = int(normalized)
        if amount < 1 or amount > MAX_VOTE_DELTA:
            return None
        return amount

    @admin.action(description='افزایش رأی عکس‌های انتخاب‌شده (تعداد دلخواه — فقط مدیر کل)')
    def increase_votes(self, request, queryset):
        if not request.user.is_superuser:
            raise PermissionDenied
        amount = self._parse_vote_count(request)
        if amount is None:
            self.message_user(request, 'تعداد رأی باید عددی صحیح بین ۱ تا ۱٬۰۰۰٬۰۰۰ باشد.', messages.ERROR)
            return
        from django.db.models import F

        count = queryset.update(vote_adjustment=F('vote_adjustment') + amount)
        log_event(event=AuditLog.Event.ADMIN_CHANGE, area='creator', user=request.user, request=request,
                  object_repr='افزایش دستی آرای عکس', details={'count': count, 'delta': amount})
        self.message_user(request, f'{amount} رأی به {count} عکس اضافه شد.', messages.SUCCESS)

    @admin.action(description='کاهش رأی عکس‌های انتخاب‌شده (تعداد دلخواه — فقط مدیر کل)')
    def decrease_votes(self, request, queryset):
        if not request.user.is_superuser:
            raise PermissionDenied
        amount = self._parse_vote_count(request)
        if amount is None:
            self.message_user(request, 'تعداد رأی باید عددی صحیح بین ۱ تا ۱٬۰۰۰٬۰۰۰ باشد.', messages.ERROR)
            return
        from django.db.models import F

        count = queryset.update(vote_adjustment=F('vote_adjustment') - amount)
        log_event(event=AuditLog.Event.ADMIN_CHANGE, area='creator', user=request.user, request=request,
                  object_repr='کاهش دستی آرای عکس', details={'count': count, 'delta': -amount})
        self.message_user(request, f'{amount} رأی از {count} عکس کم شد.', messages.SUCCESS)

    @admin.action(description='رد عکس‌های انتخاب‌شده')
    def reject_photos(self, request, queryset):
        count = queryset.update(moderation_status=YaldaEntry.Moderation.REJECTED)
        log_event(event=AuditLog.Event.ADMIN_CHANGE, area='creator', user=request.user, request=request,
                  object_repr='رد آثار عکاسی', details={'count': count})
        self.message_user(request, f'{count} عکس رد شد.', messages.SUCCESS)

    @admin.display(description='تصویر')
    def preview(self, obj):
        return format_html('<img src="{}" width="280" alt="">', obj.image.url)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(YaldaSignup, site=student_admin_site)
class YaldaSignupAdmin(AuditAdminMixin, CsvExportMixin, admin.ModelAdmin):
    list_display = ('name', 'university', 'level', 'contact', 'created_at')
    fields = ('user', 'name', 'university', 'level', 'contact', 'answer_summary', 'created_at')
    readonly_fields = fields
    actions = ('export_csv', 'export_pdf')
    csv_filename = 'yalda-signups.csv'
    pdf_title = 'ثبت‌نام‌های شطرنج نوری'

    @staticmethod
    def _created_jalali(obj):
        from accounts.templatetags.fa import jdate

        return jdate(obj.created_at, '%Y/%m/%d')

    csv_columns = (
        ('نام کاربری', lambda o: o.user.username),
        ('نام و نام خانوادگی', 'name'),
        ('دانشگاه یا مؤسسه', 'university'),
        ('شماره تماس یا ایمیل', 'contact'),
        ('سطح', 'get_level_display'),
        ('پاسخ‌های سفارشی', 'answer_summary'),
        ('زمان ثبت‌نام', lambda o: YaldaSignupAdmin._created_jalali(o)),
    )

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


class YaldaFieldInline(admin.TabularInline):
    model = YaldaField
    extra = 0
    fields = ('order', 'label', 'kind', 'placeholder', 'help_text', 'choices', 'enabled', 'required')

    def get_readonly_fields(self, request, obj=None):
        return ()

    def has_delete_permission(self, request, obj=None):
        return super().has_delete_permission(request, obj)


@admin.register(YaldaSection, site=creator_admin_site)
class YaldaSectionAdmin(AuditAdminMixin, admin.ModelAdmin):
    list_display = ('key', 'title', 'is_published', 'is_locked')
    readonly_fields = ('key',)
    list_editable = ('is_published', 'is_locked')
    inlines = (YaldaWinnerInline, YaldaFieldInline)

    def get_inlines(self, request, obj):
        if obj and obj.key in FORM_SECTIONS:
            return (YaldaWinnerInline, YaldaFieldInline)
        return (YaldaWinnerInline,)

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
            "کمیته علمی صفحهٔ اصلی",
            {"fields": ("committee_title",)},
        ),
        (
            "پانوشت و تماس",
            {
                "fields": (
                    "footer_text",
                    "footer_organizer",
                    "footer_note",
                    "footer_copyright",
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
    fieldsets = (
        ('صفحه', {'fields': ('title', 'slug', 'meta_description', 'body', 'background')}),
        ('فایل تمام‌صفحه', {'fields': ('document',), 'description': 'در صورت بارگذاری PDF یا تصویر، صفحه در یک تب جدید با نمایشگر کتاب‌خوان داخلی مرورگر (صفحه‌بندی، بزرگ‌نمایی و دانلود) باز می‌شود.'}),
        ('نمایش در منوی «بیشتر»', {'fields': ('show_in_nav', 'nav_label', 'order', 'is_published')}),
    )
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


@admin.register(YaldaField, site=creator_admin_site)
class YaldaFieldAdmin(AuditAdminMixin, admin.ModelAdmin):
    list_display = ('label', 'section', 'kind', 'order', 'enabled', 'required', 'is_custom')
    list_filter = ('section', 'kind', 'enabled', 'required')
    list_editable = ('order', 'enabled', 'required')
    search_fields = ('label', 'placeholder', 'help_text', 'key')
    ordering = ('section', 'order', 'pk')

    @admin.display(boolean=True, description='فیلد سفارشی')
    def is_custom(self, obj):
        return obj.custom

    def get_readonly_fields(self, request, obj=None):
        if obj is None:
            return ('key',)
        if obj.custom:
            return ('section', 'key')
        return ('section', 'key', 'kind')

    def has_delete_permission(self, request, obj=None):
        if not super().has_delete_permission(request, obj):
            return False
        return obj.custom if obj is not None else True

    def delete_queryset(self, request, queryset):
        protected = queryset.exclude(key__startswith='extra_')
        if protected.exists():
            self.message_user(request, 'فیلدهای اصلی فرم قابل حذف نیستند؛ فقط فیلدهای سفارشی حذف شدند.', messages.WARNING)
        custom = queryset.filter(key__startswith='extra_')
        if custom.exists():
            super().delete_queryset(request, custom)


@admin.register(TextGroup, site=creator_admin_site)
class TextGroupAdmin(AuditAdminMixin, admin.ModelAdmin):
    list_display = ('area_title', 'area', 'override_count')
    readonly_fields = ('area',)
    actions = ('reset_to_defaults',)

    @admin.display(description='بخش')
    def area_title(self, obj):
        return obj.get_area_display()

    @admin.display(description='تعداد متون ویرایش‌شده')
    def override_count(self, obj):
        return len(obj.overrides or {})

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        existing = set(TextGroup.objects.values_list('area', flat=True))
        missing = [TextGroup(area=area) for area, _ in AREA_CHOICES if area not in existing]
        if missing:
            TextGroup.objects.bulk_create(missing)
        return super().changelist_view(request, extra_context=extra_context)

    def get_form(self, request, obj=None, change=False, **kwargs):
        if obj is None or obj.area not in ALL_COPY:
            return super().get_form(request, obj, change=change, **kwargs)

        entries = ALL_COPY[obj.area][1]
        area = obj.area
        current = obj.overrides or {}

        class Meta:
            model = TextGroup
            fields = ()

        def __init__(self, *args, **form_kwargs):
            super(self.__class__, self).__init__(*args, **form_kwargs)
            inst_overrides = self.instance.overrides or {}
            for key, (_label, default) in entries.items():
                self.initial[f'copy_{key}'] = (
                    inst_overrides.get(key, default) if key in inst_overrides else default
                )

        def save(self, commit=True):
            instance = super(self.__class__, self).save(commit=False)
            overrides = {}
            for key, (_label, default) in entries.items():
                value = self.cleaned_data.get(f'copy_{key}', '')
                if value != default:
                    overrides[key] = value
            instance.overrides = overrides
            if commit:
                instance.save()
            return instance

        attrs = {'Meta': Meta, '__init__': __init__, 'save': save}
        for key, (label, default) in entries.items():
            required = (area, key) in REQUIRED_COPY
            initial = current.get(key, default) if key in current else default
            use_textarea = len(default) > 80 or '\n' in default or len(str(initial)) > 80
            help_text = f'پیش‌فرض: {default}'
            if not required:
                help_text += ' — برای حذف این نوشته از صفحه، فیلد را خالی بگذارید.'
            attrs[f'copy_{key}'] = forms.CharField(
                label=label,
                required=required,
                initial=initial,
                help_text=help_text,
                widget=(
                    forms.Textarea(attrs={'rows': 2, 'class': 'vLargeTextField'})
                    if use_textarea
                    else forms.TextInput(attrs={'class': 'vTextField'})
                ),
            )

        return type('DynamicTextGroupForm', (forms.ModelForm,), attrs)

    @admin.action(description='بازنشانی متن‌های انتخاب‌شده به پیش‌فرض')
    def reset_to_defaults(self, request, queryset):
        updated = queryset.update(overrides={})
        self.message_user(request, f'{updated} بخش به متن پیش‌فرض بازنشانی شد.', messages.SUCCESS)


# Register the singleton after the class so ``admin.site`` sees it once.
creator_admin_site.register(SiteSettings, SiteSettingsAdmin)


class ChatWidgetSettingsForm(forms.ModelForm):
    class Meta:
        model = ChatWidgetSettings
        fields = "__all__"
        widgets = {
            "bg_color": forms.TextInput(attrs={"type": "color", "style": "width:64px;height:36px;padding:2px"}),
            "header_bg_color": forms.TextInput(attrs={"type": "color", "style": "width:64px;height:36px;padding:2px"}),
            "header_text_color": forms.TextInput(attrs={"type": "color", "style": "width:64px;height:36px;padding:2px"}),
            "border_color": forms.TextInput(attrs={"type": "color", "style": "width:64px;height:36px;padding:2px"}),
            "accent_color": forms.TextInput(attrs={"type": "color", "style": "width:64px;height:36px;padding:2px"}),
            "accent_text_color": forms.TextInput(attrs={"type": "color", "style": "width:64px;height:36px;padding:2px"}),
            "agent_bubble_bg_color": forms.TextInput(attrs={"type": "color", "style": "width:64px;height:36px;padding:2px"}),
            "agent_bubble_text_color": forms.TextInput(attrs={"type": "color", "style": "width:64px;height:36px;padding:2px"}),
            "chip_bg_color": forms.TextInput(attrs={"type": "color", "style": "width:64px;height:36px;padding:2px"}),
            "chip_text_color": forms.TextInput(attrs={"type": "color", "style": "width:64px;height:36px;padding:2px"}),
            "chip_border_color": forms.TextInput(attrs={"type": "color", "style": "width:64px;height:36px;padding:2px"}),
        }


@admin.register(ChatWidgetSettings, site=creator_admin_site)
class ChatWidgetSettingsAdmin(AuditAdminMixin, admin.ModelAdmin):
    form = ChatWidgetSettingsForm
    fieldsets = (
        (
            "وضعیت و ظاهر آواتار",
            {
                "fields": (
                    "is_enabled",
                    "default_theme",
                    "allow_theme_toggle",
                    "launcher_size",
                    "robot_animations",
                )
            },
        ),
        (
            "متن‌ها و پیام‌های صفحه چت",
            {
                "fields": (
                    "title",
                    "subtitle_connecting",
                    "subtitle_waiting",
                    "subtitle_agent_prefix",
                    "welcome_message",
                    "input_placeholder",
                    "send_button_label",
                    "theme_toggle_label",
                    "guest_prompt",
                    "contact_link_label",
                    "quick_replies",
                )
            },
        ),
        (
            "پالت رنگی پوستهٔ پیش‌فرض",
            {
                "fields": (
                    "bg_color",
                    "header_bg_color",
                    "header_text_color",
                    "border_color",
                    "accent_color",
                    "accent_text_color",
                    "agent_bubble_bg_color",
                    "agent_bubble_text_color",
                    "chip_bg_color",
                    "chip_text_color",
                    "chip_border_color",
                )
            },
        ),
    )
    readonly_fields = ("updated_at",)

    def has_add_permission(self, request):
        return not ChatWidgetSettings.objects.exists() and super().has_add_permission(request)

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        obj = ChatWidgetSettings.load()
        from django.shortcuts import redirect

        return redirect(reverse("creator_admin:content_chatwidgetsettings_change", args=[obj.pk]))


@admin.register(ReviewerBankField, site=creator_admin_site)
class ReviewerBankFieldAdmin(AuditAdminMixin, admin.ModelAdmin):
    list_display = ("label", "key", "kind", "order", "enabled", "required")
    list_filter = ("kind", "enabled", "required")
    list_editable = ("order", "enabled", "required")
    search_fields = ("label", "placeholder", "help_text", "key")
    readonly_fields = ("key",)
    ordering = ("order", "pk")


class ReviewerBankEntryAdmin(AuditAdminMixin, CsvExportMixin, admin.ModelAdmin):
    list_display = ("full_name", "academic_rank", "education", "affiliation", "phone", "email", "created_at_jalali")
    search_fields = ("full_name", "academic_rank", "education", "specialties", "affiliation", "phone", "email")
    list_filter = ("academic_rank", "created_at")
    readonly_fields = (
        "full_name",
        "academic_rank",
        "education",
        "specialties",
        "affiliation",
        "phone",
        "email",
        "notes",
        "custom_answers_summary",
        "ip_address",
        "created_at",
    )
    fields = readonly_fields
    actions = ("export_csv", "export_pdf")
    csv_filename = "reviewers-bank.csv"
    pdf_title = "بانک اطلاعاتی داوران و اساتید"

    @admin.display(description="زمان ثبت", ordering="created_at")
    def created_at_jalali(self, obj):
        from accounts.templatetags.fa import jdate

        return jdate(obj.created_at, "%Y/%m/%d")

    def get_csv_columns(self, request):
        return (
            ("نام و نام خانوادگی", "full_name"),
            ("مرتبه علمی", "academic_rank"),
            ("مقطع و رشته تحصیلی", "education"),
            ("زمینه‌های تخصصی و کلیدواژه‌ها", "specialties"),
            ("محل کار / وابستگی سازمانی", "affiliation"),
            ("شماره تماس", "phone"),
            ("پست الکترونیک", "email"),
            ("وضعیت و توضیحات", "notes"),
            ("فیلدهای سفارشی", "custom_answers_summary"),
            ("زمان ثبت", "created_at_jalali"),
        )

    def has_add_permission(self, request):
        return False


student_admin_site.register(ReviewerBankEntry, ReviewerBankEntryAdmin)
