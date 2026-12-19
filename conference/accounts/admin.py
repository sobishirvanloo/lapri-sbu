"""Role-based user administration for the reviewer/student/creator sites."""
from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse, Http404, HttpResponseBadRequest, HttpResponseRedirect
from django.shortcuts import get_object_or_404
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils.html import format_html
from django.utils.decorators import method_decorator
from django.views.decorators.http import require_http_methods

from accounts.emails import send_password_setup_email
from accounts.forms import AccountAdminPasswordForm
from accounts.models import AvatarReview, User
from accounts.role_assignment import ROLE_GROUPS, ADMIN_GROUPS
from accounts.photo_moderation import approve_avatar, reject_avatar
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


class BaseSiteUserAdmin(AuditAdminMixin, CsvExportMixin, UserAdmin):
    area = "reviewer"
    change_password_form = AccountAdminPasswordForm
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
        ("شماره تلفن", "phone"),
        ("دانشگاه یا مؤسسه", "institution"),
        ("شاخه داوری", "review_field"),
        ("نقش", "get_role_display"),
        ("فعال", lambda o: "بله" if o.is_active else "خیر"),
        ("دسترسی پنل", lambda o: "بله" if o.is_staff else "خیر"),
        ("تاریخ عضویت", "date_joined_jalali"),
        ("آخرین ورود", "last_login_jalali"),
    )
    csv_filename = "users.csv"
    pdf_title = "فهرست کاربران و ثبت‌نام‌کنندگان"

    actions = ("export_csv", "export_pdf", "send_password_setup", "deactivate_users", "grant_staff_access")

    fieldsets = UserAdmin.fieldsets + (
        ("اطلاعات تکمیلی و نقش", {"fields": ("phone", "institution", "review_field", "role")}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ("اطلاعات تکمیلی و نقش", {"fields": ("phone", "institution", "review_field", "role")}),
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

        personal = ("first_name", "last_name", "email", "phone", "institution", "review_field")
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
            User.Roles.PHOTO_MODERATOR,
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
            if not change and obj.role in (*User.PROFESSOR_ROLES, User.Roles.STUDENT) and not obj.participant_role:
                obj.participant_role = obj.role
            elif change and obj.pk:
                prev = User.objects.filter(pk=obj.pk).values("role", "participant_role").first()
                if prev:
                    if not prev["participant_role"] and prev["role"] in (*User.PROFESSOR_ROLES, User.Roles.STUDENT):
                        obj.participant_role = prev["role"]
                    elif obj.role in (*User.PROFESSOR_ROLES, User.Roles.STUDENT) and not obj.participant_role:
                        obj.participant_role = obj.role
            self._apply_role_flags(obj)
            self._guard_last_superuser(request, obj, change)
        else:
            # Area admins may only manage users of their own role.
            obj.role = self.area_role
            if not obj.participant_role and obj.role in (*User.PROFESSOR_ROLES, User.Roles.STUDENT):
                obj.participant_role = obj.role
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

    def get_deleted_objects(self, objs, request):
        deleted_objects, model_count, perms_needed, protected = super().get_deleted_objects(objs, request)
        # Support chat/ticket admins deny standalone log deletion, which would otherwise
        # block even a superadmin from deleting a user account that has chat history.
        if request.user.is_superuser:
            perms_needed = set()
        return deleted_objects, model_count, perms_needed, protected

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
        if user.role == User.Roles.PROFESSOR:
            return "professor"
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

    @admin.display(description="آخرین ورود", ordering="last_login")
    def last_login_jalali(self, obj):
        from accounts.templatetags.fa import jdate

        return jdate(obj.last_login, "%Y/%m/%d") if obj.last_login else "—"


@admin.register(User, site=reviewer_admin_site)
class ReviewerSiteUserAdmin(BaseSiteUserAdmin):
    area = "reviewer"
    area_role = User.Roles.REVIEWER
    list_display = (
        "username",
        "display_name",
        "review_field",
        "email",
        "role",
        "is_active",
        "date_joined_jalali",
    )

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if obj.role == User.Roles.REVIEWER and obj.review_field:
            from reviews.services import sync_reviewer_branch_assignments

            sync_reviewer_branch_assignments(obj)

    def get_urls(self):
        return [
            path(
                "professor-access/",
                self.admin_site.admin_view(self.professor_access),
                name="professor_access",
            ),
        ] + super().get_urls()

    @method_decorator(require_http_methods(["GET", "POST"]))
    def professor_access(self, request):
        if not self.has_change_permission(request):
            raise PermissionDenied
        # Separate from get_queryset: the manager cannot edit professor-only
        # profiles, reset their passwords or export them from the user list.
        people = User.objects.filter(
            role__in=User.PROFESSOR_ROLES, is_staff=False, is_superuser=False
        )
        if request.method == "POST":
            return self._change_review_access(request, people)

        query = request.GET.get("q", "").strip()[:150]
        for term in query.split():
            people = people.filter(
                Q(username__icontains=term) | Q(first_name__icontains=term) | Q(last_name__icontains=term)
            )
        page = Paginator(people.order_by("username"), self.list_per_page).get_page(request.GET.get("page"))
        request.current_app = self.admin_site.name
        return TemplateResponse(request, "admin/professor_access.html", {
            **self.admin_site.each_context(request),
            "title": "دسترسی داوری اساتید",
            "query": query,
            "page": page,
        })

    @transaction.atomic
    def _change_review_access(self, request, people):
        transitions = {
            "grant": (User.Roles.PROFESSOR, User.Roles.REVIEWER),
            "revoke": (User.Roles.REVIEWER, User.Roles.PROFESSOR),
        }
        operation = request.POST.get("operation")
        pk = request.POST.get("user_id", "")
        if operation not in (*transitions, "set_field") or not pk.isdecimal() or len(pk) > 18:
            return HttpResponseBadRequest("درخواست نامعتبر است.")
        person = get_object_or_404(people.select_for_update(), pk=int(pk))
        if operation == "set_field":
            new_field = request.POST.get("review_field", "").strip()[:150]
            old_field = person.review_field
            person.review_field = new_field
            person.save(update_fields=["review_field"])
            if person.is_reviewer and new_field:
                from reviews.services import sync_reviewer_branch_assignments

                sync_reviewer_branch_assignments(person)
            self._audit(request, AuditLog.Event.ADMIN_CHANGE, person, {
                "target_id": person.pk, "old_review_field": old_field, "new_review_field": new_field,
            })
            self.message_user(request, f"شاخهٔ داوری {person.display_name} به‌روزرسانی شد.", messages.SUCCESS)
            return HttpResponseRedirect(request.get_full_path())
        old_role, new_role = transitions[operation]
        if person.role != old_role:
            self.message_user(request, "وضعیت دسترسی قبلاً تغییر کرده است.", messages.WARNING)
        else:
            person.role = new_role
            person.save(update_fields=["role"])
            self._sync_role_groups(person)
            if person.is_reviewer and person.review_field:
                from reviews.services import sync_reviewer_branch_assignments

                sync_reviewer_branch_assignments(person)
            self._audit(request, AuditLog.Event.ADMIN_CHANGE, person, {
                "target_id": person.pk, "old_role": old_role, "new_role": new_role,
            })
            status = "فعال" if person.is_reviewer else "لغو"
            self.message_user(request, f"دسترسی داوری {person.display_name} {status} شد.", messages.SUCCESS)
        return HttpResponseRedirect(request.get_full_path())


@admin.register(User, site=student_admin_site)
class StudentSiteUserAdmin(BaseSiteUserAdmin):
    area = "student"
    area_role = User.Roles.STUDENT
    ordering = ("-date_joined", "-pk")
    list_display = ("approved_avatar_preview", "username", "display_name", "role", "email",
                    "phone", "is_active", "date_joined_jalali")

    def get_queryset(self, request):
        if request.user.is_superuser:
            return super().get_queryset(request)
        return User.objects.filter(
            Q(role__in=(User.Roles.STUDENT, User.Roles.PROFESSOR), is_staff=False, is_superuser=False)
            | ~Q(participant_role="")
        ).exclude(is_superuser=True)

    def has_change_permission(self, request, obj=None):
        if obj is not None and not request.user.is_superuser:
            if obj.is_staff or obj.is_superuser or obj.role not in (User.Roles.STUDENT, User.Roles.PROFESSOR):
                return False
        return super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        if obj is not None and not request.user.is_superuser:
            if obj.is_staff or obj.is_superuser or obj.role not in (User.Roles.STUDENT, User.Roles.PROFESSOR):
                return False
        return super().has_delete_permission(request, obj)

    def save_model(self, request, obj, form, change):
        # The student-area manager may edit a professor's profile, but may not
        # silently turn the account into a student or grant administrative access.
        if not request.user.is_superuser and change:
            original = self.get_queryset(request).filter(pk=obj.pk).first()
            if (
                original is None
                or original.is_staff
                or original.is_superuser
                or original.role not in (User.Roles.STUDENT, User.Roles.PROFESSOR)
            ):
                raise PermissionDenied
            obj.role = original.role
        if request.user.is_superuser:
            return super().save_model(request, obj, form, change)
        obj.is_staff = False
        obj.is_superuser = False
        if obj.role == self.area_role:
            return super().save_model(request, obj, form, change)
        return AuditAdminMixin.save_model(self, request, obj, form, change)

    def get_urls(self):
        return [path('<int:user_id>/avatar/', self.admin_site.admin_view(self.avatar_preview),
                     name='accounts_user_avatar_preview')] + super().get_urls()

    @admin.display(description='تصویر پروفایل')
    def approved_avatar_preview(self, obj):
        if not obj.avatar:
            return '—'
        url = reverse('student_admin:accounts_user_avatar_preview', args=[obj.pk])
        return format_html('<img src="{}" width="46" height="46" style="object-fit:cover;border-radius:50%" alt="تصویر {}">', url, obj.username)

    def avatar_preview(self, request, user_id):
        if not self.has_view_permission(request):
            raise PermissionDenied
        person = get_object_or_404(self.get_queryset(request), pk=user_id)
        if not person.avatar:
            raise Http404
        try:
            stream = person.avatar.open('rb')
        except (OSError, ValueError) as exc:
            raise Http404 from exc
        response = FileResponse(stream, content_type='image/webp')
        response['Cache-Control'] = 'private, no-store'
        response['X-Content-Type-Options'] = 'nosniff'
        response['Content-Security-Policy'] = "default-src 'none'; sandbox"
        return response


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


@admin.register(AvatarReview, site=creator_admin_site)
class AvatarReviewAdmin(admin.ModelAdmin):
    """A content-only queue: creator admins cannot edit the user account."""
    list_display = ('username', 'display_name', 'role', 'email', 'phone', 'institution', 'photo_preview')
    readonly_fields = ('username', 'display_name', 'role', 'email', 'phone', 'institution', 'photo_preview')
    fields = readonly_fields
    search_fields = ('username', 'first_name', 'last_name', 'email', 'phone')
    actions = ('approve_selected', 'reject_selected')

    def has_module_permission(self, request):
        return creator_admin_site.has_permission(request)

    def has_view_permission(self, request, obj=None):
        return creator_admin_site.has_permission(request)

    def has_change_permission(self, request, obj=None):
        return creator_admin_site.has_permission(request)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_queryset(self, request):
        return super().get_queryset(request).exclude(pending_avatar='')

    def get_urls(self):
        return [path('preview/<int:user_id>/', self.admin_site.admin_view(self.preview),
                     name='accounts_avatarreview_preview')] + super().get_urls()

    @admin.display(description='عکس در انتظار تأیید')
    def photo_preview(self, obj):
        url = reverse('creator_admin:accounts_avatarreview_preview', args=[obj.pk])
        return format_html('<a href="{}" target="_blank" rel="noopener"><img src="{}" width="100" height="100" style="object-fit:cover" alt="پیش‌نمایش عکس"></a>', url, url)

    def preview(self, request, user_id):
        if not self.has_view_permission(request):
            raise PermissionDenied
        user = get_object_or_404(self.get_queryset(request), pk=user_id)
        try:
            stream = user.pending_avatar.open('rb')
        except (OSError, ValueError) as exc:
            raise Http404 from exc
        response = FileResponse(stream, content_type='image/webp')
        response['X-Content-Type-Options'] = 'nosniff'
        response['Content-Security-Policy'] = "default-src 'none'; sandbox"
        response['Cache-Control'] = 'private, no-store'
        return response

    @admin.action(description='تأیید و انتشار تصاویر انتخاب‌شده')
    def approve_selected(self, request, queryset):
        count = sum(approve_avatar(pk) for pk in list(queryset.values_list('pk', flat=True)))
        log_event(event=AuditLog.Event.ADMIN_CHANGE, area='creator', user=request.user, request=request,
                  object_repr='تأیید تصاویر پروفایل', details={'count': count})
        self.message_user(request, f'{count} تصویر تأیید شد.', messages.SUCCESS)

    @admin.action(description='رد تصاویر انتخاب‌شده')
    def reject_selected(self, request, queryset):
        count = sum(reject_avatar(pk) for pk in list(queryset.values_list('pk', flat=True)))
        log_event(event=AuditLog.Event.ADMIN_CHANGE, area='creator', user=request.user, request=request,
                  object_repr='رد تصاویر پروفایل', details={'count': count})
        self.message_user(request, f'{count} تصویر رد شد.', messages.SUCCESS)
