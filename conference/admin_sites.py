"""
The three separate administration sites.

None of them is the default ``admin.site``: that one is never registered in
``config.urls``, so ``/admin/`` does not exist at all.

Access rule for every site:
    active + is_staff AND (is_superuser OR member of the site's group)
"""
from pathlib import Path
import shutil

from django.conf import settings
from django.contrib.admin import AdminSite
from django.core.exceptions import PermissionDenied
from django.template.response import TemplateResponse
from django.urls import path


class RoleAdminSite(AdminSite):
    login_template = "auth/login.html"
    required_group = ""
    required_roles = ()
    area = "system"
    enable_nav_sidebar = False
    site_url = None

    site_header = ""
    site_title = ""
    index_title = ""

    def has_permission(self, request):
        return self.user_has_permission(getattr(request, "user", None))

    def user_has_permission(self, user):
        if user is None or not user.is_active or not user.is_staff:
            return False
        if user.is_superuser:
            return True
        if not self.required_group:
            return False
        if self.required_roles and user.role not in self.required_roles:
            return False
        return user.groups.filter(name=self.required_group).exists()

    def get_urls(self):
        from accounts.admin_directory import (
            manage_admins_create,
            manage_admins_delete,
            manage_admins_edit,
            manage_admins_list,
        )
        from accounts.role_assignment import assign_existing

        return [
            path("manage-admins/", self.admin_view(
                lambda request: manage_admins_list(request, self)), name="manage_admins"),
            path("manage-admins/add/", self.admin_view(
                lambda request: manage_admins_create(request, self)), name="manage_admins_add"),
            path("manage-admins/<int:pk>/edit/", self.admin_view(
                lambda request, pk: manage_admins_edit(request, self, pk)), name="manage_admins_edit"),
            path("manage-admins/<int:pk>/delete/", self.admin_view(
                lambda request, pk: manage_admins_delete(request, self, pk)), name="manage_admins_delete"),
            path("assign-existing/", self.admin_view(
                lambda request: assign_existing(request, self)), name="assign_existing"),
            path("server-status/", self.admin_view(self.server_status_view), name="server_status"),
        ] + super().get_urls()

    @staticmethod
    def _read_ram_stats():
        info = {}
        try:
            with open("/proc/meminfo", encoding="utf-8") as fh:
                for line in fh:
                    if ":" not in line:
                        continue
                    key, val = line.split(":", 1)
                    parts = val.strip().split()
                    if parts and parts[0].isdigit():
                        info[key] = int(parts[0]) * 1024
        except OSError:
            return None
        total = info.get("MemTotal", 0)
        if not total:
            return None
        available = info.get("MemAvailable", info.get("MemFree", 0))
        used = max(0, total - available)
        gib = 1024 ** 3
        mib = 1024 ** 2
        return {
            "total_gb": round(total / gib, 2),
            "used_gb": round(used / gib, 2),
            "free_gb": round(available / gib, 2),
            "total_mb": round(total / mib, 1),
            "used_mb": round(used / mib, 1),
            "free_mb": round(available / mib, 1),
            "used_pct": round(used * 100 / total, 1),
        }

    @staticmethod
    def _read_disk_stats(target_path):
        usage = shutil.disk_usage(target_path)
        gib = 1024 ** 3
        return {
            "path": str(target_path),
            "total_gb": round(usage.total / gib, 2),
            "used_gb": round(usage.used / gib, 2),
            "free_gb": round(usage.free / gib, 2),
            "used_pct": round(usage.used * 100 / usage.total, 1) if usage.total else 0.0,
        }

    def server_status_view(self, request):
        if not request.user.is_superuser:
            raise PermissionDenied
        media_root = Path(settings.MEDIA_ROOT)
        disk_target = media_root if media_root.exists() else Path(settings.BASE_DIR)
        context = {
            **self.each_context(request),
            "title": "وضعیت منابع سرور (رم و فضا)",
            "ram": self._read_ram_stats(),
            "disk_app": self._read_disk_stats(Path(settings.BASE_DIR)),
            "disk_media": self._read_disk_stats(disk_target),
        }
        return TemplateResponse(request, "admin/server_status.html", context)


class ReviewerAdminSite(RoleAdminSite):
    required_group = "reviewer_admins"
    required_roles = ("reviewer_admin",)
    area = "reviewer"
    site_header = "مدیریت داوری"
    site_title = "مدیریت داوری"
    index_title = "مدیریت داوری"

    @property
    def login_form(self):
        from django.contrib.admin.forms import AdminAuthenticationForm

        class ReviewerAdminLoginForm(AdminAuthenticationForm):
            def confirm_login_allowed(form, user):
                super().confirm_login_allowed(user)
                if not self.user_has_permission(user):
                    raise form.get_invalid_login_error()

        return ReviewerAdminLoginForm

    def each_context(self, request):
        context = super().each_context(request)
        user = request.user
        context['show_shared_review_links'] = (
            user.is_active and user.is_staff and user.role in self.required_roles
            and user.groups.filter(name=self.required_group).exists()
        )
        return context

    def get_urls(self):
        from reviews import shared_admin

        return [
            path('shared-reviews/', self.admin_view(shared_admin.dashboard), name='shared_review_dashboard'),
            path('shared-reviews/access/', self.admin_view(shared_admin.access), name='shared_review_access'),
            path('shared-reviews/<int:pk>/edit/', self.admin_view(shared_admin.edit), name='shared_review_edit'),
            path('shared-reviews/<int:pk>/delete/', self.admin_view(shared_admin.delete), name='shared_review_delete'),
        ] + super().get_urls()

    def index(self, request, extra_context=None):
        from reviews.shared_admin import dashboard

        return dashboard(request)


class StudentAdminSite(RoleAdminSite):
    required_group = "student_admins"
    required_roles = ("student_admin",)
    area = "student"
    site_header = "مدیریت شرکت‌کنندگان"
    site_title = "مدیریت شرکت‌کنندگان"
    index_title = "مدیریت شرکت‌کنندگان"
    index_template = "participants/index.html"

    def index(self, request, extra_context=None):
        from accounts.participants import participant_stats

        return super().index(request, {**(extra_context or {}), "stats": participant_stats(request)})

    def get_urls(self):
        from accounts.participants import competitions, directory, professor, release_phone, support_agents
        from accounts.registration import registration_settings

        return [
            path("registration/", self.admin_view(registration_settings), name="registration"),
            path("support-agents/", self.admin_view(support_agents), name="support_agents"),
            path('registration/release-phone/', self.admin_view(release_phone), name='release_phone'),
            path("competitions/", self.admin_view(competitions), name="competitions"),
            path("participants/", self.admin_view(directory), name="participants"),
            path("professors/", self.admin_view(directory), {"faculty": True}, name="professors"),
            path("professors/add/", self.admin_view(professor), name="professor_add"),
            path("professors/<int:pk>/", self.admin_view(professor), name="professor_detail"),
        ] + super().get_urls()


class CreatorAdminSite(RoleAdminSite):
    required_group = "creator_admins"
    required_roles = ("creator_admin",)
    area = "creator"
    site_header = "مدیریت محتوای سایت"
    site_title = "مدیریت محتوای سایت"
    index_title = "مدیریت محتوای سایت"
    index_template = "admin/creator_index.html"

    def has_permission(self, request):
        user = getattr(request, "user", None)
        if user is None or not user.is_active or not user.is_staff:
            return False
        if user.is_superuser:
            return True
        if user.role == "creator_admin" and user.groups.filter(name="creator_admins").exists():
            return True
        if user.role == "photo_moderator" and user.groups.filter(name="photo_moderators").exists():
            return True
        return False

    def index(self, request, extra_context=None):
        if not request.user.is_superuser and request.user.role == "photo_moderator":
            from django.shortcuts import redirect

            return redirect("creator_admin:photo_review")
        from accounts.admin_stats import creator_hub_stats

        return super().index(request, {**(extra_context or {}), "creator_stats": creator_hub_stats(request.user)})

    def photo_review(self, request):
        from accounts.models import PhotoReviewNotification, User
        from content.yalda_models import YaldaEntry

        context = self.each_context(request)
        notices = PhotoReviewNotification.objects.filter(recipient=request.user)
        context.update({
            'title': 'بررسی تصاویر پیش از انتشار',
            'avatar_pending_count': User.objects.exclude(pending_avatar='').count(),
            'contest_pending_count': YaldaEntry.objects.filter(
                moderation_status=YaldaEntry.Moderation.PENDING,
            ).count(),
            'new_photo_count': notices.filter(read_at__isnull=True).count(),
            'notices': notices.select_related('uploader')[:50],
            'show_contact_info': request.user.is_creator_admin,
        })
        response = TemplateResponse(request, 'admin/photo_review.html', context)
        response['Cache-Control'] = 'private, no-store'
        return response

    def photo_notification_feed(self, request):
        from django.http import JsonResponse
        from accounts.models import PhotoReviewNotification
        from accounts.photo_notifications import notice_queue_url

        notices = PhotoReviewNotification.objects.filter(recipient=request.user)
        recent = notices.select_related('uploader')[:10]
        response = JsonResponse({
            'unread_count': notices.filter(read_at__isnull=True).count(),
            'recent': [{'id': n.pk, 'kind': n.kind, 'username': n.uploader.username if n.uploader else '',
                        'url': notice_queue_url(n.kind), 'read': n.read_at is not None}
                       for n in recent],
        })
        response['Cache-Control'] = 'private, no-store'
        return response

    def photo_notification_read(self, request, pk):
        from django.http import HttpResponseNotAllowed
        from django.shortcuts import get_object_or_404, redirect
        from django.utils import timezone
        from accounts.models import PhotoReviewNotification
        from accounts.photo_notifications import notice_queue_url

        if request.method != 'POST':
            return HttpResponseNotAllowed(['POST'])
        notice = get_object_or_404(PhotoReviewNotification, pk=pk, recipient=request.user)
        PhotoReviewNotification.objects.filter(pk=pk, recipient=request.user, read_at__isnull=True).update(
            read_at=timezone.now())
        return redirect(notice_queue_url(notice.kind))

    def get_urls(self):
        from accounts.photo_moderators import photo_moderators
        from content.opto_solutions import superadmin_opto_solutions
        from content.opto_reset import maze_reset_view

        return [
            path('opto-maze-reset/', self.admin_view(maze_reset_view), name='opto_maze_reset'),
            path('photo-moderators/', self.admin_view(photo_moderators), name='photo_moderators'),
            path('photo-review/', self.admin_view(self.photo_review), name='photo_review'),
            path('photo-review/notifications/', self.admin_view(self.photo_notification_feed),
                 name='photo_notification_feed'),
            path('photo-review/notifications/<int:pk>/read/', self.admin_view(self.photo_notification_read),
                 name='photo_notification_read'),
            path("opto-maze-solutions/", superadmin_opto_solutions, name="opto_maze_solutions"),
        ] + super().get_urls()


reviewer_admin_site = ReviewerAdminSite(name="reviewer_admin")
student_admin_site = StudentAdminSite(name="student_admin")
creator_admin_site = CreatorAdminSite(name="creator_admin")
