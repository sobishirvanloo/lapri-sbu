"""Authentication, password and dashboard views for all areas."""
from functools import partial
from typing import ClassVar

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import (
    LoginView,
    LogoutView,
    PasswordChangeView,
    PasswordResetConfirmView,
    PasswordResetView,
)
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Q
from django.http import FileResponse, Http404, HttpResponseRedirect
from django.shortcuts import redirect
from django.urls import Resolver404, resolve, reverse, reverse_lazy
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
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
    UserProfileForm,
)
from accounts.models import PhotoReviewNotification, User
from accounts.photo_notifications import notify_photo_upload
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
            and (user.is_superuser or user.has_any_role(self.authentication_form.allowed_roles))
        ):
            return HttpResponseRedirect(self.get_success_url())
        return super().get(request, *args, **kwargs)

    def get_success_url(self):
        # Django validates the host and scheme. Allow public Yalda pages and user profile.
        target = self.get_redirect_url()
        dashboard = reverse(f"{self.request.resolver_match.namespace}:dashboard")
        if target:
            try:
                match = resolve(target.partition("?")[0])
            except Resolver404:
                match = None
            if match and match.view_name == "accounts:profile":
                return target
            if (
                self.request.resolver_match.namespace in ("student", "professor")
                and target.startswith("/quantum-yalda/")
                and match
                and match.view_name in {"content:yalda", "content:yalda_chess", "content:yalda_gallery", "content:yalda_work"}
            ):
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

    def get_success_url(self):
        if self.request.user.is_authenticated and self.request.user.role == User.Roles.PHOTO_MODERATOR:
            return reverse("creator_admin:photo_review")
        return super().get_success_url()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            {
                "area": "creator",
                "page_title": "ورود مدیران محتوا و ناظران تصاویر",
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


class PublicLogoutView(LogoutView):
    """POST-only site-wide logout returning directly to the public homepage."""

    next_page = reverse_lazy("content:home")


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
    allowed_roles = (User.Roles.CREATOR_ADMIN, User.Roles.PHOTO_MODERATOR)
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
            from accounts.admin_stats import reviewer_hub_stats

            context["area"] = "reviewer"
            context["review_stats"] = reviewer_hub_stats()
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
        from accounts.admin_stats import creator_hub_stats

        context = super().get_context_data(**kwargs)
        stats = creator_hub_stats(self.request.user)
        context.update({"area": "creator", "creator_stats": stats, **stats})
        return context


class MealMenuMixin:
    def get_context_data(self, **kwargs):
        from content.models import MealOption

        return super().get_context_data(**kwargs) | {'meal_options': MealOption.objects.filter(is_active=True)}


class ProfessorMealView(MealMenuMixin, ProfessorPageView):
    template_name = 'professor/meal.html'


class StudentMealView(MealMenuMixin, RoleRequiredMixin, TemplateView):
    template_name = "student/meal.html"
    allowed_roles = (User.Roles.STUDENT, User.Roles.STUDENT_ADMIN)
    allow_superuser = True
    login_url = "/student/login/"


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


def _profile_links(user):
    if user.is_superuser:
        return reverse("reviewer_admin:index"), reverse("creator:password_change"), AuditLog.Area.SYSTEM
    mapping = {
        User.Roles.STUDENT: ("student:dashboard", "student:password_change", AuditLog.Area.STUDENT),
        User.Roles.STUDENT_ADMIN: ("student:dashboard", "student:password_change", AuditLog.Area.STUDENT),
        User.Roles.PROFESSOR: ("professor:dashboard", "professor:password_change", AuditLog.Area.PROFESSOR),
        User.Roles.REVIEWER: ("professor:dashboard", "professor:password_change", AuditLog.Area.REVIEWER),
        User.Roles.REVIEWER_ADMIN: ("reviewer_admin:index", "reviewer_admin:password_change", AuditLog.Area.REVIEWER),
        User.Roles.CREATOR_ADMIN: ("creator:dashboard", "creator:password_change", AuditLog.Area.CREATOR),
        User.Roles.PHOTO_MODERATOR: ("creator_admin:photo_review", "creator:password_change", AuditLog.Area.CREATOR),
        User.Roles.SUPPORT_AGENT: ("support:panel", "support:password_change", AuditLog.Area.SUPPORT),
    }
    dash_name, pw_name, area = mapping.get(user.role, ("content:home", "", AuditLog.Area.SYSTEM))
    return reverse(dash_name), (reverse(pw_name) if pw_name else ""), area


class ProfileView(LoginRequiredMixin, TemplateView):
    """Beautiful self-service user profile with secure avatar management and game stats."""

    template_name = "accounts/profile.html"
    login_url = "/student/login/"

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not request.user.is_active:
            raise PermissionDenied("حساب کاربری غیرفعال است.")
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        from content.models import YaldaSection
        from content.yalda_models import OptoMazeScore, YaldaEntry, YaldaSignup, YaldaVote

        context = super().get_context_data(**kwargs)
        user = self.request.user
        dash_url, pw_url, area = _profile_links(user)
        score_rec = OptoMazeScore.objects.filter(user=user).first()
        scores_map = (score_rec.level_scores or {}) if score_rec else {}
        stage_rows = [
            {"level": lvl, "score": int(scores_map.get(str(lvl), 0) or 0)}
            for lvl in range(1, 11)
        ]
        my_rank = None
        if score_rec and score_rec.total_score > 0:
            my_rank = OptoMazeScore.objects.filter(total_score__gt=score_rec.total_score).count() + 1

        chess_signup = YaldaSignup.objects.filter(user=user).first()

        sections_by_key = {
            sec.key: sec
            for sec in YaldaSection.objects.filter(key__in=("golden", "yalda", "chess", "innovation")).prefetch_related("winners")
        }
        user_entries = {
            entry.section.key: entry
            for entry in YaldaEntry.objects.filter(user=user).select_related("section").annotate(vote_count=Count("votes"))
        }
        votes_by_section = {}
        for vote in YaldaVote.objects.filter(user=user).select_related("section", "entry").order_by("slot"):
            votes_by_section.setdefault(vote.section.key, []).append(vote)

        photo_specs = (
            ("golden", "جایزه فوتون طلایی", "#golden-photon-section"),
            ("yalda", "جایزه فوتون یلدایی", "#yalda-photon-section"),
        )
        photo_competitions = []
        yalda_base_url = reverse("content:yalda")

        for key, fallback_title, anchor in photo_specs:
            sec = sections_by_key.get(key)
            entry = user_entries.get(key)
            sec_votes = votes_by_section.get(key, [])
            is_published = bool(sec and sec.is_published)
            is_locked = bool(sec and sec.is_locked)
            submissions_open = bool(sec and sec.submissions_open and not is_locked and is_published)
            voting_open = bool(sec and sec.voting_open and not is_locked and is_published)

            rank = None
            total_entries = 0
            thumb_url = ""
            work_url = ""
            if entry:
                if sec and entry.is_visible and entry.moderation_status == YaldaEntry.Moderation.APPROVED:
                    visible_works = YaldaEntry.objects.filter(
                        section=sec, is_visible=True, moderation_status=YaldaEntry.Moderation.APPROVED
                    ).annotate(score=Count("votes"))
                    total_entries = visible_works.count()
                    ahead = visible_works.filter(
                        Q(score__gt=entry.vote_count)
                        | (
                            Q(score=entry.vote_count)
                            & (Q(created_at__gt=entry.created_at) | Q(created_at=entry.created_at, pk__lt=entry.pk))
                        )
                    ).count()
                    rank = ahead + 1
                    if is_published:
                        thumb_url = reverse("content:yalda_image", args=[entry.pk])
                        work_url = reverse("content:yalda_work", args=[key, entry.pk])

            cast_items = []
            for vote in sec_votes:
                if vote.entry and vote.entry.is_visible and vote.entry.moderation_status == YaldaEntry.Moderation.APPROVED:
                    cast_items.append({
                        "title": vote.entry.title,
                        "url": reverse("content:yalda_work", args=[key, vote.entry_id]) if is_published else "",
                    })
                else:
                    cast_items.append({"title": "اثر حذف‌شده یا مخفی", "url": ""})

            photo_competitions.append({
                "key": key,
                "title": sec.title if sec else fallback_title,
                "eyebrow": sec.eyebrow if sec else "",
                "is_published": is_published,
                "is_locked": is_locked,
                "submissions_open": submissions_open,
                "voting_open": voting_open,
                "entry": entry,
                "rank": rank,
                "total_entries": total_entries,
                "thumb_url": thumb_url,
                "work_url": work_url,
                "gallery_url": reverse("content:yalda_gallery", args=[key]) if is_published else "",
                "submit_url": f"{yalda_base_url}{anchor}",
                "votes_cast_count": len(sec_votes),
                "cast_items": cast_items,
            })

        innovation_sec = sections_by_key.get("innovation")
        innovation_card = {
            "title": innovation_sec.title if innovation_sec else "چالش نوآوری",
            "eyebrow": innovation_sec.eyebrow if innovation_sec else "اعلام برگزیدگان نهایی",
            "description": innovation_sec.description if innovation_sec else "",
            "is_published": bool(innovation_sec and innovation_sec.is_published),
            "is_locked": bool(innovation_sec and innovation_sec.is_locked),
            "winners": list(innovation_sec.winners.all()) if innovation_sec else [],
            "url": f"{yalda_base_url}#innovation-challenge-section",
        }

        context.update({
            "public_auth": True,
            "area": area,
            "dashboard_url": dash_url,
            "password_change_url": pw_url,
            "form": kwargs.get("form") or UserProfileForm(instance=user),
            "maze_score": score_rec,
            "maze_rank": my_rank,
            "chess_signup": chess_signup,
            "stage_rows": stage_rows,
            "photo_competitions": photo_competitions,
            "innovation_card": innovation_card,
        })
        return context

    def post(self, request, *args, **kwargs):
        form = UserProfileForm(request.POST, request.FILES, instance=request.user)
        if not form.is_valid():
            request.user.refresh_from_db()
            return self.render_to_response(self.get_context_data(form=form), status=400)

        new_avatar = form.cleaned_data.get("avatar_file")
        remove_avatar = bool(form.cleaned_data.get("remove_avatar"))
        _, _, audit_area = _profile_links(request.user)
        changed_fields = list(form.changed_data)

        with transaction.atomic():
            actor = User.objects.select_for_update().get(pk=request.user.pk)
            old_pending_name = actor.pending_avatar.name if actor.pending_avatar else ""
            pending_storage = actor.pending_avatar.storage
            old_avatar_name = actor.avatar.name if actor.avatar else ""
            old_storage = actor.avatar.storage if actor.avatar else None
            update_fields = ["first_name", "last_name", "institution", "email", "bio"]
            for f in update_fields:
                setattr(actor, f, form.cleaned_data[f])
            if new_avatar is not None:
                actor.pending_avatar.save(new_avatar.name, new_avatar, save=False)
                update_fields.append("pending_avatar")
            elif remove_avatar:
                if actor.avatar:
                    actor.avatar = ""
                    update_fields.append("avatar")
                if actor.pending_avatar:
                    actor.pending_avatar = ""
                    update_fields.append("pending_avatar")
            actor.save(update_fields=update_fields)
            if new_avatar is not None:
                notify_photo_upload(uploader=actor, kind=PhotoReviewNotification.Kind.AVATAR,
                                    object_key=actor.pk)
            if (new_avatar is not None or remove_avatar) and old_pending_name:
                transaction.on_commit(partial(pending_storage.delete, old_pending_name), robust=True)
            if remove_avatar and new_avatar is None and old_avatar_name and old_storage:
                transaction.on_commit(partial(old_storage.delete, old_avatar_name), robust=True)
            request.user.refresh_from_db()

        log_event(
            event=AuditLog.Event.ADMIN_CHANGE,
            area=audit_area,
            user=request.user,
            request=request,
            object_repr="ویرایش پروفایل کاربری",
            details={
                "fields": [f for f in changed_fields if f in ("first_name", "last_name", "institution", "email", "bio")],
                "avatar_updated": bool(new_avatar is not None),
                "avatar_removed": bool(remove_avatar and new_avatar is None),
            },
        )
        messages.success(request, (
            "عکس شما در انتظار تأیید ادمین است؛ سایر تغییرات ذخیره شدند."
            if new_avatar is not None else "تغییرات پروفایل شما با موفقیت ذخیره شد."
        ))
        return redirect("accounts:profile")


@never_cache
@require_http_methods(["GET", "HEAD"])
@login_required(login_url="/student/login/")
def pending_avatar_view(request):
    """Only the uploader may view an unapproved avatar."""
    if not request.user.is_active or not request.user.pending_avatar:
        raise Http404
    try:
        stream = request.user.pending_avatar.open("rb")
    except (OSError, ValueError) as exc:
        raise Http404 from exc
    response = FileResponse(stream, content_type="image/webp", filename="pending-avatar.webp")
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Security-Policy"] = "default-src 'none'; sandbox"
    response["Cache-Control"] = "private, no-store"
    return response


@never_cache
@require_http_methods(["GET", "HEAD"])
@login_required(login_url="/student/login/")
def profile_avatar_view(request):
    """Serve strictly the authenticated caller's sanitized WebP avatar (no IDOR)."""
    if not request.user.is_active or not request.user.avatar:
        raise Http404
    try:
        stream = request.user.avatar.open("rb")
    except (OSError, ValueError) as exc:
        raise Http404 from exc
    response = FileResponse(stream, content_type="image/webp", filename="avatar.webp")
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Security-Policy"] = "default-src 'none'; sandbox"
    response["Cache-Control"] = "private, no-store"
    return response
