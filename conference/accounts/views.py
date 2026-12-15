"""Authentication, password and dashboard views for all areas."""
from typing import ClassVar

from django.contrib.auth.views import (
    LoginView,
    LogoutView,
    PasswordChangeView,
    PasswordResetConfirmView,
    PasswordResetView,
)
from django.http import HttpResponseRedirect
from django.urls import Resolver404, resolve, reverse, reverse_lazy
from django.views.generic import TemplateView

from accounts.access import RoleRequiredMixin
from accounts.forms import (
    AccountSetPasswordForm,
    CreatorLoginForm,
    CreatorPasswordResetForm,
    ProfessorLoginForm,
    ProfessorPasswordResetForm,
    ReviewerLoginForm,
    ReviewerPasswordResetForm,
    StudentLoginForm,
    StudentPasswordResetForm,
    StyledPasswordChangeForm,
)
from accounts.models import User
from audit.models import AuditLog
from audit.utils import log_event


# ---------------------------------------------------------------------------
# Login / logout
# ---------------------------------------------------------------------------
class AreaLoginView(LoginView):
    def get_context_data(self, **kwargs):
        from accounts.models import RegistrationPolicy

        context = super().get_context_data(**kwargs)
        area = self.request.resolver_match.namespace
        context['public_auth'] = True
        if area in ('student', 'professor') and not self.request.user.is_authenticated:
            context['can_register'] = area in RegistrationPolicy.current().open_roles()
        return context

    def get(self, request, *args, **kwargs):
        user = request.user
        if (
            request.resolver_match.namespace in ("professor", "reviewer")
            and user.is_authenticated and user.is_active
            and (user.is_superuser or user.role in self.authentication_form.allowed_roles)
        ):
            return HttpResponseRedirect(self.get_success_url())
        return super().get(request, *args, **kwargs)

    def get_success_url(self):
        # Django validates the host and scheme. Only allow public Yalda pages outside the portal.
        target = self.get_redirect_url()
        dashboard = reverse(f"{self.request.resolver_match.namespace}:dashboard")
        if self.request.resolver_match.namespace in ('student', 'professor') and target.startswith('/quantum-yalda/'):
            try:
                match = resolve(target.partition('?')[0])
            except Resolver404:
                return dashboard
            if match.view_name in {'content:yalda', 'content:yalda_chess', 'content:yalda_gallery', 'content:yalda_work'}:
                return target
        if target.startswith(dashboard) and target.split("?", 1)[0] != self.request.path:
            return target
        return dashboard


class ReviewerLoginView(AreaLoginView):
    template_name = "auth/login.html"
    authentication_form = ReviewerLoginForm
    redirect_authenticated_user = False

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            {
                "area": "reviewer",
                "page_title": "ورود داوران",
                "login_action": reverse("reviewer:login"),
                "reset_url": reverse("reviewer:password_reset"),
            }
        )
        return context


class ProfessorLoginView(AreaLoginView):
    template_name = "auth/login.html"
    authentication_form = ProfessorLoginForm
    extra_context: ClassVar[dict] = {
        "area": "professor",
        "page_title": "ورود اساتید",
        "login_action": reverse_lazy("professor:login"),
        "reset_url": reverse_lazy("professor:password_reset"),
    }


class StudentLoginView(AreaLoginView):
    template_name = "auth/login.html"
    authentication_form = StudentLoginForm
    redirect_authenticated_user = False

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            {
                "area": "student",
                "page_title": "ورود دانشجویان و مدیر شرکت‌کنندگان",
                "login_action": reverse("student:login"),
                "reset_url": reverse("student:password_reset"),
            }
        )
        return context


class CreatorLoginView(AreaLoginView):
    template_name = "auth/login.html"
    authentication_form = CreatorLoginForm
    redirect_authenticated_user = False

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            {
                "area": "creator",
                "page_title": "ورود مدیران محتوا",
                "login_action": reverse("creator:login"),
                "reset_url": reverse("creator:password_reset"),
            }
        )
        return context


class AreaLogoutView(LogoutView):
    """POST-only logout (the audit signal records the event)."""

    next_page = reverse_lazy("reviewer:login")


class ReviewerLogoutView(AreaLogoutView):
    next_page = reverse_lazy("reviewer:login")


class ProfessorLogoutView(AreaLogoutView):
    next_page = reverse_lazy("professor:login")


class StudentLogoutView(AreaLogoutView):
    next_page = reverse_lazy("student:login")


class CreatorLogoutView(AreaLogoutView):
    next_page = reverse_lazy("creator:login")


# ---------------------------------------------------------------------------
# Password change
# ---------------------------------------------------------------------------
class BasePasswordChangeView(RoleRequiredMixin, PasswordChangeView):
    template_name = "auth/password_change_form.html"
    form_class = StyledPasswordChangeForm
    area = "reviewer"

    def form_valid(self, form):
        response = super().form_valid(form)
        log_event(
            event=AuditLog.Event.PASSWORD_CHANGED,
            area=self.area,
            user=self.request.user,
            request=self.request,
            username_attempted=self.request.user.get_username(),
        )
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["area"] = self.area
        return context


class ReviewerPasswordChangeView(BasePasswordChangeView):
    area = "reviewer"
    allowed_roles = (User.Roles.REVIEWER, User.Roles.REVIEWER_ADMIN)
    allow_superuser = True
    login_url = "/reviewer/login/"
    success_url = reverse_lazy("reviewer:password_change_done")


class ProfessorPasswordChangeView(BasePasswordChangeView):
    area = "professor"
    allowed_roles = User.PROFESSOR_ROLES
    allow_superuser = True
    login_url = reverse_lazy("professor:login")
    success_url = reverse_lazy("professor:password_change_done")


class StudentPasswordChangeView(BasePasswordChangeView):
    area = "student"
    allowed_roles = (User.Roles.STUDENT, User.Roles.STUDENT_ADMIN)
    allow_superuser = True
    login_url = "/student/login/"
    success_url = reverse_lazy("student:password_change_done")


class CreatorPasswordChangeView(BasePasswordChangeView):
    area = "creator"
    allowed_roles = (User.Roles.CREATOR_ADMIN,)
    allow_superuser = True
    login_url = "/creator/login/"
    success_url = reverse_lazy("creator:password_change_done")


# ---------------------------------------------------------------------------
# Password reset / setup
# ---------------------------------------------------------------------------
class BasePasswordResetView(PasswordResetView):
    template_name = "auth/password_reset_form.html"
    subject_template_name = "auth/password_reset_subject.txt"
    area = "reviewer"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["area"] = self.area
        return context


class ReviewerPasswordResetView(BasePasswordResetView):
    area = "reviewer"
    form_class = ReviewerPasswordResetForm
    email_template_name = "auth/password_reset_email_reviewer.txt"
    success_url = reverse_lazy("reviewer:password_reset_done")


class ProfessorPasswordResetView(BasePasswordResetView):
    area = "professor"
    form_class = ProfessorPasswordResetForm
    email_template_name = "auth/password_reset_email_professor.txt"
    success_url = reverse_lazy("professor:password_reset_done")


class StudentPasswordResetView(BasePasswordResetView):
    area = "student"
    form_class = StudentPasswordResetForm
    email_template_name = "auth/password_reset_email_student.txt"
    success_url = reverse_lazy("student:password_reset_done")


class CreatorPasswordResetView(BasePasswordResetView):
    area = "creator"
    form_class = CreatorPasswordResetForm
    email_template_name = "auth/password_reset_email_creator.txt"
    success_url = reverse_lazy("creator:password_reset_done")


class BasePasswordResetConfirmView(PasswordResetConfirmView):
    form_class = AccountSetPasswordForm
    template_name = "auth/password_reset_confirm.html"
    post_reset_login = False
    area = "reviewer"

    def form_valid(self, form):
        response = super().form_valid(form)
        log_event(
            event=AuditLog.Event.PASSWORD_CHANGED,
            area=self.area,
            user=self.user,
            request=self.request,
            username_attempted=self.user.get_username() if self.user else "",
            details={"flow": "password_setup"},
        )
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["area"] = self.area
        return context


class ReviewerPasswordResetConfirmView(BasePasswordResetConfirmView):
    area = "reviewer"
    success_url = reverse_lazy("reviewer:password_reset_complete")


class ProfessorPasswordResetConfirmView(BasePasswordResetConfirmView):
    area = "professor"
    success_url = reverse_lazy("professor:password_reset_complete")


class StudentPasswordResetConfirmView(BasePasswordResetConfirmView):
    area = "student"
    success_url = reverse_lazy("student:password_reset_complete")


class CreatorPasswordResetConfirmView(BasePasswordResetConfirmView):
    area = "creator"
    success_url = reverse_lazy("creator:password_reset_complete")


class PasswordResetEmailSentView(TemplateView):
    template_name = "auth/password_reset_done.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["area"] = self.request.resolver_match.namespace
        return context


class PasswordResetFinishedView(TemplateView):
    template_name = "auth/password_reset_complete.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["area"] = self.request.resolver_match.namespace
        return context


# ---------------------------------------------------------------------------
# Dashboards
# ---------------------------------------------------------------------------
class ProfessorPageView(RoleRequiredMixin, TemplateView):
    allowed_roles = User.PROFESSOR_ROLES
    allow_superuser = True
    login_url = reverse_lazy("professor:login")
    extra_context: ClassVar[dict] = {"area": "professor"}


class ProfessorDashboardView(ProfessorPageView):
    template_name = "professor/dashboard.html"

    def get_context_data(self, **kwargs):
        from content.models import ImportantDate, SiteSettings

        context = super().get_context_data(**kwargs)
        context["conference"] = SiteSettings.load()
        context["dates"] = ImportantDate.objects.filter(is_published=True, category='dates')
        return context


class ReviewerDashboardView(RoleRequiredMixin, TemplateView):
    template_name = "reviewer/dashboard.html"
    allowed_roles = (User.Roles.REVIEWER, User.Roles.REVIEWER_ADMIN)
    allow_superuser = True
    login_url = "/reviewer/login/"

    def get(self, request, *args, **kwargs):
        export_fmt = request.GET.get("export")
        if export_fmt in ("csv", "pdf") and not request.user.is_reviewer_admin:
            from reviews.services import export_reviewer_assignments, reviewer_assignments

            assignments = reviewer_assignments(request.user)
            return export_reviewer_assignments(request, assignments, export_fmt)
        return super().get(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        from reviews.services import reviewer_assignments

        context = super().get_context_data(**kwargs)
        if self.request.user.is_reviewer_admin:
            context["area"] = "reviewer"
            return context
        assignments = list(reviewer_assignments(self.request.user))
        oral = [a for a in assignments if a.paper.kind == "oral"]
        poster = [a for a in assignments if a.paper.kind == "poster"]
        context.update(
            {
                "area": "reviewer",
                "oral_assignments": oral,
                "poster_assignments": poster,
            }
        )
        return context


class StudentDashboardView(RoleRequiredMixin, TemplateView):
    template_name = "student/dashboard.html"
    allowed_roles = (User.Roles.STUDENT, User.Roles.STUDENT_ADMIN)
    allow_superuser = True
    login_url = "/student/login/"

    def get_template_names(self):
        if self.request.user.is_student_admin:
            return ["participants/dashboard.html"]
        return super().get_template_names()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["area"] = "student"
        if self.request.user.is_student_admin:
            from accounts.participants import participant_stats

            context["stats"] = participant_stats(self.request)
        return context


class CreatorDashboardView(RoleRequiredMixin, TemplateView):
    template_name = "creator/dashboard.html"
    allowed_roles = (User.Roles.CREATOR_ADMIN,)
    allow_superuser = True
    login_url = "/creator/login/"

    def get_context_data(self, **kwargs):
        from content.models import ImportantDate, Page, SiteFile, Topic

        context = super().get_context_data(**kwargs)
        context.update(
            {
                "area": "creator",
                "page_count": Page.objects.count(),
                "published_page_count": Page.objects.filter(
                    is_published=True
                ).count(),
                "topic_count": Topic.objects.count(),
                "date_count": ImportantDate.objects.count(),
                "file_count": SiteFile.objects.count(),
            }
        )
        return context


class StudentComingSoonView(RoleRequiredMixin, TemplateView):
    template_name = "student/coming_soon.html"
    allowed_roles = (User.Roles.STUDENT, User.Roles.STUDENT_ADMIN)
    allow_superuser = True
    login_url = "/student/login/"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["area"] = "student"
        context["service_name"] = self.kwargs.get("service_name", "")
        return context
