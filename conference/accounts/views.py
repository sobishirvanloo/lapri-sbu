"""Authentication, password and dashboard views for all areas."""
from django.contrib.auth.views import (
    LoginView,
    LogoutView,
    PasswordChangeView,
    PasswordResetConfirmView,
    PasswordResetView,
)
from django.urls import reverse, reverse_lazy
from django.views.generic import TemplateView

from accounts.access import RoleRequiredMixin
from accounts.forms import (
    CreatorLoginForm,
    CreatorPasswordResetForm,
    ReviewerLoginForm,
    ReviewerPasswordResetForm,
    StyledPasswordChangeForm,
    StudentLoginForm,
    StudentPasswordResetForm,
)
from accounts.models import User
from audit.models import AuditLog
from audit.utils import log_event


# ---------------------------------------------------------------------------
# Login / logout
# ---------------------------------------------------------------------------
class AreaLoginView(LoginView):
    def get_success_url(self):
        # Django validates the host and scheme; keep redirects in this portal.
        target = self.get_redirect_url()
        dashboard = reverse(f"{self.request.resolver_match.namespace}:dashboard")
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


class StudentLoginView(AreaLoginView):
    template_name = "auth/login.html"
    authentication_form = StudentLoginForm
    redirect_authenticated_user = False

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            {
                "area": "student",
                "page_title": "ورود دانشجویان",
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
class ReviewerDashboardView(RoleRequiredMixin, TemplateView):
    template_name = "reviewer/dashboard.html"
    allowed_roles = (User.Roles.REVIEWER, User.Roles.REVIEWER_ADMIN)
    allow_superuser = True
    login_url = "/reviewer/login/"

    def get_context_data(self, **kwargs):
        from reviews.models import Assignment

        context = super().get_context_data(**kwargs)
        assignments = (
            Assignment.objects.filter(reviewer=self.request.user)
            .select_related("paper", "review")
            .order_by("paper__kind", "paper__code")
        )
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

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["area"] = "student"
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
