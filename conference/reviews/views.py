"""Reviewer-facing views (oral and poster forms)."""
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.generic import TemplateView, View

from accounts.access import RoleRequiredMixin
from accounts.models import User
from audit.models import AuditLog
from audit.utils import log_event
from reviews.forms import build_review_form
from reviews.models import Assignment, Review
from reviews.services import criteria_limits


class ReviewerAreaMixin(RoleRequiredMixin):
    allowed_roles = (User.Roles.REVIEWER, User.Roles.REVIEWER_ADMIN)
    allow_superuser = True
    login_url = "/reviewer/login/"


def _assignment_for(request, pk, kind):
    return get_object_or_404(
        Assignment.objects.select_related("paper", "reviewer"),
        pk=pk,
        reviewer=request.user,
        paper__kind=kind,
    )


class ReviewListView(ReviewerAreaMixin, TemplateView):
    template_name = "reviewer/review_list.html"
    kind = "oral"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        assignments = (
            Assignment.objects.filter(reviewer=self.request.user, paper__kind=self.kind)
            .select_related("paper", "review")
            .order_by("paper__code")
        )
        context.update(
            {
                "area": "reviewer",
                "kind": self.kind,
                "assignments": assignments,
                "kind_label": "ارائه‌های شفاهی" if self.kind == "oral" else "پوسترها",
            }
        )
        return context


class ReviewDetailView(ReviewerAreaMixin, View):
    kind = "oral"
    template_name = "reviewer/review_form.html"

    def get(self, request, pk):
        assignment = _assignment_for(request, pk, self.kind)
        review, _created = Review.objects.get_or_create(assignment=assignment)
        criteria = self._criteria()
        form = build_review_form(review)
        return render(
            request,
            self.template_name,
            self._context(assignment, review, form, criteria),
        )

    def post(self, request, pk):
        assignment = _assignment_for(request, pk, self.kind)
        review, _created = Review.objects.get_or_create(assignment=assignment)

        if review.is_final:
            raise PermissionDenied("این داوری نهایی شده و قابل ویرایش نیست.")

        criteria = self._criteria()
        form = build_review_form(review, data=request.POST)
        if form.is_valid():
            try:
                form.save()
            except ValidationError as exc:
                # A criterion / rule may have changed between rendering and
                # submitting; never surface that as a 500.
                form.add_error(None, exc)
            else:
                action = request.POST.get("action")
                if action == "final":
                    event = AuditLog.Event.REVIEW_FINALIZED
                    message = "داوری با موفقیت ثبت نهایی شد."
                else:
                    event = AuditLog.Event.REVIEW_SAVED_DRAFT
                    message = "پیش‌نویس داوری ذخیره شد."
                log_event(
                    event=event,
                    area="reviewer",
                    user=request.user,
                    request=request,
                    object_repr=str(assignment.paper),
                    details={
                        "paper_code": assignment.paper.code,
                        "kind": self.kind,
                        "totals": form.computed_totals(),
                    },
                )
                messages.success(request, message)
                return redirect(
                    "reviews:oral_detail"
                    if self.kind == "oral"
                    else "reviews:poster_detail",
                    pk=assignment.pk,
                )

        messages.error(request, "لطفاً خطاهای فرم را برطرف کنید.")
        return render(
            request,
            self.template_name,
            self._context(assignment, review, form, criteria),
        )

    def _criteria(self):
        from reviews.services import criteria_for

        return criteria_for(self.kind)

    def _context(self, assignment, review, form, criteria):
        from django.utils import timezone

        from accounts.templatetags.fa import jdate

        review.refresh_from_db()
        readonly = review.is_final
        rows = []
        if readonly:
            scores = {s.criterion_id: s.value for s in review.scores.all()}
            for criterion in criteria:
                rows.append(
                    {
                        "criterion": criterion,
                        "value": scores.get(criterion.pk),
                    }
                )
        return {
            "area": "reviewer",
            "kind": self.kind,
            "assignment": assignment,
            "paper": assignment.paper,
            "review": review,
            "criteria": criteria,
            "form": form,
            "readonly": readonly,
            "rows": rows,
            "score_fields": [
                (criterion, form[f"score_{criterion.pk}"]) for criterion in criteria
            ],
            "totals": review.totals(),
            "limits": criteria_limits(self.kind),
            "today_jalali": jdate(timezone.now(), "%Y/%m/%d"),
        }


class OralListView(ReviewListView):
    kind = "oral"


class PosterListView(ReviewListView):
    kind = "poster"


class OralDetailView(ReviewDetailView):
    kind = "oral"


class PosterDetailView(ReviewDetailView):
    kind = "poster"


class ReviewPrintView(RoleRequiredMixin, View):
    """Optional print-friendly view mirroring the paper form."""

    allowed_roles = (
        User.Roles.REVIEWER,
        User.Roles.REVIEWER_ADMIN,
    )
    allow_superuser = True
    login_url = "/reviewer/login/"

    def get(self, request, pk):
        assignment = get_object_or_404(
            Assignment.objects.select_related("paper", "reviewer"), pk=pk
        )
        is_admin = request.user.is_staff and (
            request.user.is_superuser
            or request.user.groups.filter(name="reviewer_admins").exists()
        )
        if not is_admin and assignment.reviewer_id != request.user.pk:
            raise Http404
        review = getattr(assignment, "review", None)
        if review is None:
            raise Http404
        scores = {s.criterion_id: s.value for s in review.scores.all()}
        from reviews.services import criteria_for

        criteria = criteria_for(assignment.paper.kind)
        return render(
            request,
            "reviewer/review_print.html",
            {
                "assignment": assignment,
                "paper": assignment.paper,
                "review": review,
                "criteria": criteria,
                "scores": scores,
                "totals": review.totals(),
                "limits": criteria_limits(assignment.paper.kind),
            },
        )
