"""Role-based user administration for the reviewer/student/creator sites."""
from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import Group

from accounts.emails import send_password_setup_email
from accounts.models import User
from admin_sites import creator_admin_site, reviewer_admin_site, student_admin_site
from audit.admin_mixins import AuditAdminMixin, CsvExportMixin
from audit.models import AuditLog
from audit.utils import log_event

ADMIN_ROLES = (
    User.Roles.REVIEWER_ADMIN,
    User.Roles.STUDENT_ADMIN,
    User.Roles.CREATOR_ADMIN,
    User.Roles.SUPERADMIN,
)
ROLE_GROUPS = {
    User.Roles.REVIEWER_ADMIN: "reviewer_admins",
    User.Roles.STUDENT_ADMIN: "student_admins",
    User.Roles.CREATOR_ADMIN: "creator_admins",
}
ADMIN_GROUPS = tuple(ROLE_GROUPS.values())


class BaseSiteUserAdmin(AuditAdminMixin, CsvExportMixin, UserAdmin):
    area = "reviewer"
    list_display = (
        "username",
        "display_name",
        "email",
        "role",
        "is_active",
        "is_staff",
        "date_joined_jalali",
    )
    list_filter = ("role", "is_active", "is_staff")
    search_fields = ("username", "first_name", "last_name", "email")
    date_hierarchy = "date_joined"
    readonly_fields = ("last_login", "date_joined")
    ordering = ("username",)
    list_per_page = 50
    csv_columns = (
        ("نام کاربری", "username"),
        ("نام", "first_name"),
        ("نام خانوادگی", "last_name"),
        ("ایمیل", "email"),
        ("نقش", "get_role_display"),
        ("فعال", lambda o: "بله" if o.is_active else "خیر"),
        ("staff", lambda o: "بله" if o.is_staff else "خیر"),
    )
    csv_filename = "users.csv"

    actions = ("export_csv", "send_password_setup", "deactivate_users", "grant_staff_access")

    fieldsets = UserAdmin.fieldsets + (
        ("نقش", {"fields": ("role",)}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ("نقش", {"fields": ("role",)}),
    )

    # ------------------------------------------------------------------
    # Queryset / form scoping
    # ------------------------------------------------------------------
    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        if request.user.is_superuser:
            return queryset
        return queryset.filter(role=self.area_role)

    def get_fieldsets(self, request, obj=None):
        """Area admins must not be able to grant roles, staff or groups."""
        if request.user.is_superuser:
            return super().get_fieldsets(request, obj)

        personal = ("first_name", "last_name", "email")
        if obj is None:
            return (
                (None, {"fields": ("username", "password1", "password2")}),
                ("اطلاعات شخصی", {"fields": personal}),
                ("وضعیت", {"fields": ("is_active",)}),
            )
        return (
            (None, {"fields": ("username", "password")}),
            ("اطلاعات شخصی", {"fields": personal}),
            ("وضعیت", {"fields": ("is_active",)}),
        )

    # ------------------------------------------------------------------
    # Role / flag / group consistency
    # ------------------------------------------------------------------
    @staticmethod
    def _apply_role_flags(user):
        if user.role == User.Roles.SUPERADMIN:
            user.is_staff = True
            user.is_superuser = True
        elif user.role in (
            User.Roles.REVIEWER_ADMIN,
            User.Roles.STUDENT_ADMIN,
            User.Roles.CREATOR_ADMIN,
        ):
            user.is_staff = True
            user.is_superuser = False
        else:
            user.is_staff = False
            user.is_superuser = False

    def _guard_last_superuser(self, request, obj, change):
        """Never allow the last superadmin to demote or deactivate itself."""
        if not change or not obj.pk:
            return

        others = User.objects.filter(is_superuser=True, is_active=True).exclude(pk=obj.pk)
        if not obj.is_superuser and not others.exists():
            obj.role = User.Roles.SUPERADMIN
            obj.is_superuser = True
            obj.is_staff = True
            obj.is_active = True
            self.message_user(
                request,
                "امکان حذف نقش آخرین مدیر کل وجود ندارد؛ نقش superadmin حفظ شد.",
                messages.ERROR,
            )
        elif obj.is_superuser and not obj.is_active:
            if not others.filter(is_active=True).exists():
                obj.is_active = True
                self.message_user(
                    request,
                    "آخرین مدیر کل فعال را نمی‌توان غیرفعال کرد.",
                    messages.ERROR,
                )

    def _sync_role_groups(self, user):
        """Keep group membership derived from the role, never stale."""
        desired = ROLE_GROUPS.get(user.role)
        if desired:
            group, _ = Group.objects.get_or_create(name=desired)
            user.groups.add(group)
            user.groups.remove(*Group.objects.filter(name__in=ADMIN_GROUPS).exclude(pk=group.pk))
        else:
            user.groups.remove(*Group.objects.filter(name__in=ADMIN_GROUPS))

    def save_model(self, request, obj, form, change):
        if request.user.is_superuser:
            self._apply_role_flags(obj)
            self._guard_last_superuser(request, obj, change)
        else:
            # Area admins may only manage users of their own role.
            obj.role = self.area_role
            obj.is_staff = False
            obj.is_superuser = False

        super().save_model(request, obj, form, change)

    def save_related(self, request, form, formsets, change):
        # Django writes the submitted groups after save_model. Reconcile last.
        super().save_related(request, form, formsets, change)
        self._sync_role_groups(form.instance)

    # ------------------------------------------------------------------
    # Deletion safety
    # ------------------------------------------------------------------
    @staticmethod
    def _has_final_reviews(user):
        return user.assignments.filter(review__status="final").exists()

    def has_delete_permission(self, request, obj=None):
        if obj is not None and self._has_final_reviews(obj):
            return False
        return super().has_delete_permission(request, obj)

    def delete_model(self, request, obj):
        if self._has_final_reviews(obj):
            self.message_user(
                request,
                "این کاربر داوری نهایی ثبت‌شده دارد و قابل حذف نیست؛ "
                "برای حفظ نتایج، او را غیرفعال کنید.",
                messages.ERROR,
            )
            return
        if obj.pk == request.user.pk:
            self.message_user(
                request, "حساب خودتان را نمی‌توانید حذف کنید.", messages.ERROR
            )
            return
        if (
            obj.is_superuser
            and obj.is_active
            and not User.objects.filter(is_superuser=True, is_active=True)
            .exclude(pk=obj.pk)
            .exists()
        ):
            self.message_user(
                request, "آخرین مدیر کل را نمی‌توان حذف کرد.", messages.ERROR
            )
            return
        super().delete_model(request, obj)

    def delete_queryset(self, request, queryset):
        # Never delete the account performing the action. Any other superadmin
        # may be removed because the requester itself always remains.
        protected_ids = [
            user.pk for user in queryset if self._has_final_reviews(user)
        ]
        targets = queryset.exclude(pk=request.user.pk).exclude(pk__in=protected_ids)
        skipped = queryset.count() - targets.count()
        if protected_ids:
            self.message_user(
                request,
                f"{len(protected_ids)} کاربر دارای داوری نهایی از حذف مستثنی شد؛ "
                "آن‌ها را غیرفعال کنید.",
                messages.WARNING,
            )
        if skipped - len(protected_ids):
            self.message_user(
                request,
                f"{skipped - len(protected_ids)} حساب (حساب جاری) از حذف گروهی مستثنی شد.",
                messages.WARNING,
            )
        super().delete_queryset(request, targets)

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def _email_area(self, user):
        if user.role in (User.Roles.STUDENT, User.Roles.STUDENT_ADMIN):
            return "student"
        if user.role == User.Roles.CREATOR_ADMIN:
            return "creator"
        return "reviewer"

    @admin.action(description="ارسال ایمیل تنظیم/بازیابی رمز عبور")
    def send_password_setup(self, request, queryset):
        sent = failed = 0
        for user in queryset:
            if not user.email:
                failed += 1
                continue
            try:
                send_password_setup_email(
                    user, area=self._email_area(user), request=request
                )
                sent += 1
            except Exception as exc:  # pragma: no cover - SMTP failures
                failed += 1
                self.message_user(
                    request,
                    f"ارسال ایمیل برای {user.username} ناموفق بود: {exc}",
                    messages.ERROR,
                )
        if sent:
            self.message_user(
                request, f"{sent} ایمیل تنظیم رمز ارسال شد.", messages.SUCCESS
            )
        if failed:
            self.message_user(
                request,
                f"{failed} کاربر ایمیل معتبر نداشت یا ارسال نشد.",
                messages.WARNING,
            )

    @admin.action(description="غیرفعال‌کردن کاربران انتخاب‌شده")
    def deactivate_users(self, request, queryset):
        targets = queryset.exclude(pk=request.user.pk).exclude(is_superuser=True)
        count = targets.update(is_active=False)
        skipped = queryset.count() - count
        log_event(
            event=AuditLog.Event.ADMIN_CHANGE,
            area=self.area,
            user=request.user,
            request=request,
            object_repr=f"{count} users deactivated",
            details={
                "usernames": list(targets.values_list("username", flat=True)),
                "skipped": skipped,
            },
        )
        self.message_user(request, f"{count} کاربر غیرفعال شد.", messages.SUCCESS)
        if skipped:
            self.message_user(
                request,
                f"{skipped} حساب (مدیر کل یا حساب جاری) غیرفعال نشد.",
                messages.WARNING,
            )

    @admin.action(description="همگام‌سازی دسترسی staff با نقش")
    def grant_staff_access(self, request, queryset):
        count = 0
        for user in queryset:
            if user.role in ADMIN_ROLES and not user.is_staff:
                user.is_staff = True
                user.save(update_fields=["is_staff"])
                count += 1
        log_event(
            event=AuditLog.Event.ADMIN_CHANGE,
            area=self.area,
            user=request.user,
            request=request,
            object_repr=f"{count} users granted staff",
        )
        self.message_user(
            request,
            f"{count} کاربر دسترسی staff گرفت. (فقط نقش‌های مدیریتی)",
            messages.SUCCESS,
        )

    # ------------------------------------------------------------------
    # Display
    # ------------------------------------------------------------------
    @admin.display(description="تاریخ عضویت", ordering="date_joined")
    def date_joined_jalali(self, obj):
        from accounts.templatetags.fa import jdate

        return jdate(obj.date_joined, "%Y/%m/%d")


@admin.register(User, site=reviewer_admin_site)
class ReviewerSiteUserAdmin(BaseSiteUserAdmin):
    area = "reviewer"
    area_role = User.Roles.REVIEWER


@admin.register(User, site=student_admin_site)
class StudentSiteUserAdmin(BaseSiteUserAdmin):
    area = "student"
    area_role = User.Roles.STUDENT


@admin.register(User, site=creator_admin_site)
class CreatorSiteUserAdmin(BaseSiteUserAdmin):
    """Only the superadmin may create/manage content administrators here.

    Creator admins themselves can edit site content, but never user accounts.
    """

    area = "creator"
    area_role = User.Roles.CREATOR_ADMIN

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser and super().has_delete_permission(
            request, obj
        )
