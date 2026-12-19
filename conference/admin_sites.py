"""
The three separate administration sites.

None of them is the default ``admin.site``: that one is never registered in
``config.urls``, so ``/admin/`` does not exist at all.

Access rule for every site:
    active + is_staff AND (is_superuser OR member of the site's group)
"""
from django.contrib.admin import AdminSite
from django.template.response import TemplateResponse
from django.urls import path


class RoleAdminSite(AdminSite):
    login_template = "auth/login.html"
    required_group = ""
    required_roles = ()
    area = "system"

    site_header = ""
    site_title = ""
    index_title = ""

    def has_permission(self, request):
        user = getattr(request, "user", None)
        if user is None or not user.is_active or not user.is_staff:
            return False
        if user.is_superuser:
            return True
        if not self.required_group:
            return False
        if self.required_roles and user.role not in self.required_roles:
            return False
        return user.groups.filter(name=self.required_group).exists()


class ReviewerAdminSite(RoleAdminSite):
    required_group = "reviewer_admins"
    required_roles = ("reviewer_admin",)
    area = "reviewer"
    site_header = "مدیریت داوری"
    site_title = "مدیریت داوری"
    index_title = "مدیریت داوری"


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
        from content.opto_solutions import superadmin_opto_solutions
        from content.opto_reset import maze_reset_view

        return [
            path('opto-maze-reset/', self.admin_view(maze_reset_view), name='opto_maze_reset'),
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
