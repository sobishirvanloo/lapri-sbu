"""Creator-admin management for dedicated photo-only moderator accounts."""
from django.contrib import messages
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods

from accounts.models import User
from audit.models import AuditLog
from audit.utils import log_event


class PhotoModeratorCreationForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "first_name", "last_name", "email")


def _sync_photo_moderator_group(user, *, grant=True):
    group, _ = Group.objects.get_or_create(name="photo_moderators")
    stale = Group.objects.filter(name__in=("reviewer_admins", "student_admins", "creator_admins"))
    if grant:
        user.groups.add(group)
        user.groups.remove(*stale)
    else:
        user.groups.remove(group, *stale)


@sensitive_post_parameters("password1", "password2")
@never_cache
@require_http_methods(["GET", "POST"])
@transaction.atomic
def photo_moderators(request):
    """Allow creator_admin (and superadmin) to create or promote photo-only moderators."""
    from admin_sites import creator_admin_site

    if not request.user.is_active or not request.user.is_creator_admin or not creator_admin_site.has_permission(request):
        raise PermissionDenied

    form = PhotoModeratorCreationForm()
    query = request.GET.get("q", "").strip()[:120]

    if request.method == "POST":
        operation = request.POST.get("operation", "create")

        if operation == "create":
            form = PhotoModeratorCreationForm(request.POST)
            if form.is_valid():
                mod = form.save(commit=False)
                mod.role = User.Roles.PHOTO_MODERATOR
                mod.participant_role = ""
                mod.is_staff = True
                mod.is_superuser = False
                mod.is_active = True
                mod.save()
                _sync_photo_moderator_group(mod, grant=True)
                log_event(
                    event=AuditLog.Event.ADMIN_ADD,
                    area="creator",
                    request=request,
                    user=request.user,
                    object_repr=f"photo moderator created: {mod.username}",
                    details={"target_id": mod.pk, "role": mod.role, "source": "standalone"},
                )
                messages.success(request, f"حساب ناظر تصاویر «{mod.display_name}» ساخته شد.")
                return redirect("creator_admin:photo_moderators")

        elif operation == "promote":
            raw_id = str(request.POST.get("user_id", "")).strip()
            if not raw_id.isascii() or not raw_id.isdecimal() or len(raw_id) > 18:
                messages.error(request, "شناسه کاربر نامعتبر است.")
                return redirect("creator_admin:photo_moderators")
            candidate = get_object_or_404(
                User.objects.select_for_update().filter(
                    role__in=(*User.PROFESSOR_ROLES, User.Roles.STUDENT),
                    is_staff=False,
                    is_superuser=False,
                    is_active=True,
                ),
                pk=int(raw_id),
            )
            previous_role = candidate.role
            if not candidate.participant_role:
                candidate.participant_role = previous_role
            candidate.role = User.Roles.PHOTO_MODERATOR
            candidate.is_staff = True
            candidate.is_superuser = False
            candidate.save(update_fields=["participant_role", "role", "is_staff", "is_superuser"])
            _sync_photo_moderator_group(candidate, grant=True)
            log_event(
                event=AuditLog.Event.ADMIN_CHANGE,
                area="creator",
                request=request,
                user=request.user,
                object_repr=f"photo moderator promoted: {candidate.username}",
                details={
                    "target_id": candidate.pk,
                    "previous_role": previous_role,
                    "new_role": candidate.role,
                    "participant_role": candidate.participant_role,
                },
            )
            messages.success(
                request,
                f"دسترسی ناظر تصاویر به «{candidate.display_name}» داده شد (در فهرست شرکت‌کنندگان باقی می‌ماند).",
            )
            return redirect("creator_admin:photo_moderators")

        elif operation == "revoke":
            raw_id = str(request.POST.get("user_id", "")).strip()
            if not raw_id.isascii() or not raw_id.isdecimal() or len(raw_id) > 18:
                messages.error(request, "شناسه کاربر نامعتبر است.")
                return redirect("creator_admin:photo_moderators")
            mod = get_object_or_404(
                User.objects.select_for_update().filter(
                    role=User.Roles.PHOTO_MODERATOR,
                    is_superuser=False,
                ),
                pk=int(raw_id),
            )
            if mod.participant_role in (*User.PROFESSOR_ROLES, User.Roles.STUDENT):
                mod.role = mod.participant_role
                mod.is_staff = False
                mod.save(update_fields=["role", "is_staff"])
                msg = f"دسترسی تأیید عکس «{mod.display_name}» لغو و به نقش قبلی بازگردانده شد."
            else:
                mod.role = User.Roles.STUDENT
                mod.is_staff = False
                mod.is_active = False
                mod.save(update_fields=["role", "is_staff", "is_active"])
                msg = f"حساب مستقل ناظر تصاویر «{mod.display_name}» غیرفعال شد."
            _sync_photo_moderator_group(mod, grant=False)
            log_event(
                event=AuditLog.Event.ADMIN_CHANGE,
                area="creator",
                request=request,
                user=request.user,
                object_repr=f"photo moderator revoked: {mod.username}",
                details={"target_id": mod.pk, "restored_role": mod.role, "is_active": mod.is_active},
            )
            messages.warning(request, msg)
            return redirect("creator_admin:photo_moderators")

    moderators = list(
        User.objects.filter(role=User.Roles.PHOTO_MODERATOR, is_superuser=False).order_by("username")
    )
    candidates = []
    if query:
        qs = User.objects.filter(
            role__in=(*User.PROFESSOR_ROLES, User.Roles.STUDENT),
            is_staff=False,
            is_superuser=False,
            is_active=True,
        )
        for term in query.split():
            qs = qs.filter(
                Q(username__icontains=term)
                | Q(first_name__icontains=term)
                | Q(last_name__icontains=term)
                | Q(email__icontains=term)
            )
        candidates = list(qs.order_by("username")[:25])

    request.current_app = creator_admin_site.name
    return TemplateResponse(
        request,
        "admin/photo_moderators.html",
        {
            **creator_admin_site.each_context(request),
            "title": "مدیریت ناظران تصاویر (ادمین تأیید عکس)",
            "form": form,
            "moderators": moderators,
            "candidates": candidates,
            "query": query,
        },
    )
