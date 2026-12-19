"""Superadmin-only unified management console for all admins, managers, and reviewers."""
from django import forms
from django.contrib import messages
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import Group
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods

from accounts.admin import BaseSiteUserAdmin
from accounts.models import User
from accounts.role_assignment import ADMIN_GROUPS, ROLE_GROUPS
from audit.models import AuditLog
from audit.utils import log_event

MANAGED_ROLES = (
    User.Roles.SUPERADMIN,
    User.Roles.CREATOR_ADMIN,
    User.Roles.PHOTO_MODERATOR,
    User.Roles.STUDENT_ADMIN,
    User.Roles.REVIEWER_ADMIN,
    User.Roles.SUPPORT_AGENT,
    User.Roles.REVIEWER,
)

ROLE_TABS = (
    ("all", "همه", Q()),
    ("superadmin", "مدیران کل", Q(role=User.Roles.SUPERADMIN) | Q(is_superuser=True)),
    ("creator_admin", "مدیران محتوا", Q(role=User.Roles.CREATOR_ADMIN)),
    ("photo_moderator", "ناظران تصاویر", Q(role=User.Roles.PHOTO_MODERATOR)),
    ("student_admin", "مدیران شرکت‌کنندگان", Q(role=User.Roles.STUDENT_ADMIN)),
    ("reviewer_admin", "مدیران داوری", Q(role=User.Roles.REVIEWER_ADMIN)),
    ("support_agent", "اپراتورهای چت", Q(role=User.Roles.SUPPORT_AGENT)),
    ("reviewer", "داوران", Q(role=User.Roles.REVIEWER) | Q(participant_role=User.Roles.REVIEWER)),
)
ROLE_TAB_MAP = {key: (label, flt) for key, label, flt in ROLE_TABS}


def _require_superuser(request, site):
    if (
        not site.has_permission(request)
        or not request.user.is_authenticated
        or not request.user.is_active
        or not request.user.is_superuser
    ):
        raise PermissionDenied("این بخش منحصراً برای مدیر کل (Super Admin) قابل دسترسی است.")


def _managed_queryset():
    return (
        User.objects.filter(
            Q(role__in=MANAGED_ROLES)
            | Q(is_superuser=True)
            | Q(is_staff=True)
            | Q(participant_role=User.Roles.REVIEWER)
        )
        .prefetch_related("groups")
        .distinct()
    )


def _sync_managed_user(user, *, previous_role=None):
    """Apply consistent flags, groups, and preserve participant_role on promotion."""
    if (
        previous_role in (*User.PROFESSOR_ROLES, User.Roles.STUDENT)
        and user.role not in (*User.PROFESSOR_ROLES, User.Roles.STUDENT)
        and not user.participant_role
    ):
        user.participant_role = previous_role
    BaseSiteUserAdmin._apply_role_flags(user)
    user.save()
    desired = ROLE_GROUPS.get(user.role)
    if desired:
        group, _ = Group.objects.get_or_create(name=desired)
        user.groups.add(group)
        user.groups.remove(*Group.objects.filter(name__in=ADMIN_GROUPS).exclude(pk=group.pk))
    else:
        user.groups.remove(*Group.objects.filter(name__in=ADMIN_GROUPS))


def _related_counts(user):
    from content.yalda_models import OptoMazeScore, YaldaEntry, YaldaVote
    from reviews.models import Assignment, Review
    from support.models import ChatMessage, ChatRoom, Ticket

    items = [
        ("تخصیص‌های داوری", Assignment.objects.filter(reviewer=user).count(), "حذف آبشاری"),
        ("فرم‌های داوری", Review.objects.filter(assignment__reviewer=user).count(), "حذف آبشاری"),
        ("آثار عکاسی یلدا", YaldaEntry.objects.filter(user=user).count(), "حذف آبشاری"),
        ("آرای یلدا", YaldaVote.objects.filter(user=user).count(), "حذف آبشاری"),
        ("امتیاز هزارتو", OptoMazeScore.objects.filter(user=user).count(), "حذف آبشاری"),
        ("تیکت‌های ثبت‌شده", Ticket.objects.filter(user=user).count(), "حذف آبشاری"),
        ("گفت‌وگوهای چت (کاربر)", ChatRoom.objects.filter(user=user).count(), "حذف آبشاری"),
        ("گفت‌وگوهای چت (اپراتور)", ChatRoom.objects.filter(agent=user).count(), "پاک‌شدن ارجاع"),
        ("پیام‌های چت", ChatMessage.objects.filter(sender=user).count(), "پاک‌شدن ارجاع"),
    ]
    return [{"label": label, "count": count, "effect": effect} for label, count, effect in items if count > 0]


class ManagedAccountCreateForm(UserCreationForm):
    role = forms.ChoiceField(
        label="نقش مدیریتی / داور",
        choices=[(r.value, r.label) for r in MANAGED_ROLES],
        initial=User.Roles.REVIEWER,
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = (
            "username",
            "first_name",
            "last_name",
            "email",
            "phone",
            "institution",
            "review_field",
            "role",
            "is_active",
        )


class ManagedAccountEditForm(forms.ModelForm):
    new_password = forms.CharField(
        label="رمز عبور جدید (اختیاری)",
        required=False,
        widget=forms.PasswordInput(render_value=False),
        help_text="اگر می‌خواهید رمز قبلی تغییر نکند، این فیلد را خالی بگذارید.",
    )

    class Meta:
        model = User
        fields = (
            "username",
            "first_name",
            "last_name",
            "email",
            "phone",
            "institution",
            "review_field",
            "role",
            "is_active",
            "is_support_banned",
        )

    def clean_new_password(self):
        pwd = self.cleaned_data.get("new_password") or ""
        if pwd:
            validate_password(pwd, user=self.instance)
        return pwd


def _other_active_superusers_exist(exclude_pk):
    return User.objects.filter(is_superuser=True, is_active=True).exclude(pk=exclude_pk).exists()


@never_cache
@require_http_methods(["GET"])
def manage_admins_list(request, site):
    _require_superuser(request, site)
    base = _managed_queryset()

    agg_kwargs = {
        f"cnt_{key}": Count("pk", filter=flt, distinct=True) if key != "all" else Count("pk", distinct=True)
        for key, _, flt in ROLE_TABS
    }
    raw_counts = base.aggregate(**agg_kwargs)
    tabs = [
        {"key": key, "label": label, "count": raw_counts.get(f"cnt_{key}", 0) or 0}
        for key, label, _ in ROLE_TABS
    ]

    active_tab = request.GET.get("role", "all").strip()
    if active_tab not in ROLE_TAB_MAP:
        active_tab = "all"

    qs = base
    if active_tab != "all":
        qs = qs.filter(ROLE_TAB_MAP[active_tab][1])

    query = request.GET.get("q", "").strip()[:150]
    if query:
        for term in query.split():
            qs = qs.filter(
                Q(username__icontains=term)
                | Q(first_name__icontains=term)
                | Q(last_name__icontains=term)
                | Q(email__icontains=term)
                | Q(phone__icontains=term)
                | Q(institution__icontains=term)
                | Q(review_field__icontains=term)
            )

    qs = qs.order_by("-is_superuser", "role", "username")
    page = Paginator(qs, 50).get_page(request.GET.get("page"))

    request.current_app = site.name
    response = TemplateResponse(
        request,
        "admin/manage_admins.html",
        {
            **site.each_context(request),
            "site_namespace": site.name,
            "title": "مدیریت یکپارچه همه ادمین‌ها، مدیران و داوران",
            "tabs": tabs,
            "active_tab": active_tab,
            "query": query,
            "page": page,
        },
    )
    response["Cache-Control"] = "private, no-store"
    return response


@sensitive_post_parameters("password1", "password2")
@never_cache
@require_http_methods(["GET", "POST"])
@transaction.atomic
def manage_admins_create(request, site):
    _require_superuser(request, site)
    form = ManagedAccountCreateForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save(commit=False)
        _sync_managed_user(user, previous_role=None)
        log_event(
            event=AuditLog.Event.ADMIN_ADD,
            area=AuditLog.Area.SYSTEM,
            request=request,
            user=request.user,
            object_repr=f"managed account created: {user.username}",
            details={"target_id": user.pk, "username": user.username, "role": user.role},
        )
        messages.success(request, f"حساب «{user.display_name}» با نقش «{user.get_role_display()}» ساخته شد.")
        return redirect(f"{site.name}:manage_admins")

    request.current_app = site.name
    response = TemplateResponse(
        request,
        "admin/manage_admin_form.html",
        {
            **site.each_context(request),
            "site_namespace": site.name,
            "title": "ساخت حساب ادمین یا داور جدید",
            "is_create": True,
            "form": form,
        },
    )
    response["Cache-Control"] = "private, no-store"
    return response


@sensitive_post_parameters("new_password")
@never_cache
@require_http_methods(["GET", "POST"])
@transaction.atomic
def manage_admins_edit(request, site, pk):
    _require_superuser(request, site)
    target = get_object_or_404(User.objects.select_for_update(), pk=pk)
    previous_role = target.role
    was_active_super = target.is_superuser and target.is_active

    form = ManagedAccountEditForm(request.POST or None, instance=target)
    if request.method == "POST" and form.is_valid():
        updated = form.save(commit=False)
        will_be_active_super = (updated.role == User.Roles.SUPERADMIN) and updated.is_active
        if was_active_super and not will_be_active_super and not _other_active_superusers_exist(target.pk):
            form.add_error(None, "امکان تنزل مقام یا غیرفعال‌کردن آخرین مدیر کل فعال وجود ندارد.")
        else:
            new_pwd = form.cleaned_data.get("new_password") or ""
            if new_pwd:
                updated.set_password(new_pwd)
            _sync_managed_user(updated, previous_role=previous_role)
            log_event(
                event=AuditLog.Event.ADMIN_CHANGE,
                area=AuditLog.Area.SYSTEM,
                request=request,
                user=request.user,
                object_repr=f"managed account updated: {updated.username}",
                details={
                    "target_id": updated.pk,
                    "username": updated.username,
                    "old_role": previous_role,
                    "new_role": updated.role,
                    "is_active": updated.is_active,
                    "password_changed": bool(new_pwd),
                },
            )
            messages.success(request, f"اطلاعات «{updated.display_name}» ذخیره شد.")
            return redirect(f"{site.name}:manage_admins")

    request.current_app = site.name
    response = TemplateResponse(
        request,
        "admin/manage_admin_form.html",
        {
            **site.each_context(request),
            "site_namespace": site.name,
            "title": f"ویرایش حساب: {target.display_name}",
            "is_create": False,
            "target": target,
            "form": form,
        },
    )
    response["Cache-Control"] = "private, no-store"
    return response


@never_cache
@require_http_methods(["GET", "POST"])
@transaction.atomic
def manage_admins_delete(request, site, pk):
    _require_superuser(request, site)
    target = get_object_or_404(User.objects.select_for_update(), pk=pk)

    is_self = target.pk == request.user.pk
    is_last_super = target.is_superuser and target.is_active and not _other_active_superusers_exist(target.pk)
    impacts = _related_counts(target)

    if request.method == "POST":
        if is_self:
            messages.error(request, "امکان حذف حساب کاربری فعلی خودتان وجود ندارد.")
            return redirect(f"{site.name}:manage_admins")
        if is_last_super:
            messages.error(request, "امکان حذف آخرین مدیر کل فعال وجود ندارد.")
            return redirect(f"{site.name}:manage_admins")
        if request.POST.get("confirm") != "on":
            messages.error(request, "برای حذف دائمی از دیتابیس، تیک تأیید را فعال کنید.")
            return redirect(f"{site.name}:manage_admins_delete", pk=target.pk)

        snapshot = {
            "deleted_user_id": target.pk,
            "deleted_username": target.username,
            "deleted_full_name": target.display_name,
            "deleted_role": target.role,
            "deleted_participant_role": target.participant_role,
            "impacts": impacts,
        }
        log_event(
            event=AuditLog.Event.ADMIN_DELETE,
            area=AuditLog.Area.SYSTEM,
            request=request,
            user=request.user,
            object_repr=f"managed account deleted: {target.username}",
            details=snapshot,
        )
        display = target.display_name
        uname = target.username
        target.delete()
        messages.warning(request, f"حساب «{display}» ({uname}) به‌طور کامل از دیتابیس حذف شد.")
        return redirect(f"{site.name}:manage_admins")

    request.current_app = site.name
    response = TemplateResponse(
        request,
        "admin/manage_admin_delete.html",
        {
            **site.each_context(request),
            "site_namespace": site.name,
            "title": f"حذف دائمی از دیتابیس: {target.display_name}",
            "target": target,
            "is_self": is_self,
            "is_last_super": is_last_super,
            "impacts": impacts,
        },
    )
    response["Cache-Control"] = "private, no-store"
    return response
