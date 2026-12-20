"""Reviewer-facing views (oral and poster forms)."""
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.generic import TemplateView, View

from accounts.access import RoleRequiredMixin
from accounts.models import User
from audit.models import AuditLog
from audit.utils import log_event
from reviews.forms import build_review_form
from reviews.models import Assignment, Review, SharedReviewAccess
from reviews.services import (criteria_limits, export_reviewer_assignments,
                              reviewer_assignments, search_reviewer_assignments,
                              visible_reviewer_assignments)


class ReviewerAreaMixin(RoleRequiredMixin):
    # The management dashboard and read-only print view have separate gates.
    allowed_roles = (User.Roles.REVIEWER,)
    login_url = "/reviewer/login/"


def _assignment_for(request, pk, kind):
    qs = visible_reviewer_assignments(Assignment.objects.select_related("paper", "reviewer").filter(
        pk=pk,
        reviewer=request.user,
        paper__kind=kind,
    ))
    if request.user.review_field:
        qs = qs.filter(paper__field=request.user.review_field)
    return get_object_or_404(qs)


class ReviewListView(ReviewerAreaMixin, TemplateView):
    template_name = "reviewer/review_list.html"
    kind = "oral"

    def get(self, request, *args, **kwargs):
        export_fmt = request.GET.get("export")
        assignments = search_reviewer_assignments(
            reviewer_assignments(request.user, kind=self.kind), request.GET,
        )
        if export_fmt in ("csv", "pdf"):
            return export_reviewer_assignments(request, assignments, export_fmt, kind=self.kind)
        return super().get(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        assignments = search_reviewer_assignments(
            reviewer_assignments(self.request.user, kind=self.kind), self.request.GET,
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
        review = getattr(assignment, "review", None) or Review(assignment=assignment)
        form = build_review_form(review)
        return render(
            request,
            self.template_name,
            {
                **self._context(assignment, review, form),
                'legacy_submission_closed': SharedReviewAccess.objects.filter(pk=1).exists(),
            },
        )

    def post(self, request, pk):
        if SharedReviewAccess.objects.filter(pk=1).exists():
            raise PermissionDenied("ثبت داوری فقط از ورودی‌های جدید انجام می‌شود.")
        assignment = _assignment_for(request, pk, self.kind)
        review = getattr(assignment, "review", None) or Review(assignment=assignment)

        if review.is_final:
            raise PermissionDenied("این داوری نهایی شده و قابل ویرایش نیست.")

        form = build_review_form(review, data=request.POST)
        if form.is_valid():
            try:
                review = form.save()
            except ValidationError as exc:
                # A criterion / rule may have changed between rendering and
                # submitting; never surface that as a 500.
                form.add_error(None, exc.messages)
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
                        "totals": review.totals(),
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
            self._context(assignment, review, form),
        )

    def _context(self, assignment, review, form):
        from django.utils import timezone

        from accounts.templatetags.fa import jdate

        criteria = form.criteria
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
            "totals": review.totals() if review.pk else form.computed_totals(),
            "limits": criteria_limits(self.kind, criteria),
            "today_jalali": jdate(review.finalized_at or timezone.now(), "%Y/%m/%d"),
        }


class OralListView(ReviewListView):
    kind = "oral"


class PosterListView(ReviewListView):
    kind = "poster"


class OralDetailView(ReviewDetailView):
    kind = "oral"


class PosterDetailView(ReviewDetailView):
    kind = "poster"


class PaperDownloadView(ReviewerAreaMixin, View):
    def get(self, request, pk):
        qs = visible_reviewer_assignments(Assignment.objects.select_related("paper").filter(
            pk=pk,
            reviewer=request.user,
        ))
        if request.user.review_field:
            qs = qs.filter(paper__field=request.user.review_field)
        assignment = get_object_or_404(qs)
        paper = assignment.paper
        if not paper.document:
            raise Http404("فایلی برای این مقاله بارگذاری نشده است.")
        try:
            stream = paper.document.open("rb")
        except (OSError, ValueError) as exc:
            raise Http404("فایل مقاله در دسترس نیست.") from exc
        response = FileResponse(
            stream,
            as_attachment=True,
            filename=paper.document_name or paper.document.name.rsplit("/", 1)[-1],
        )
        response["X-Content-Type-Options"] = "nosniff"
        return response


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
        from admin_sites import reviewer_admin_site

        is_admin = reviewer_admin_site.has_permission(request)
        if not is_admin and assignment.reviewer_id != request.user.pk:
            raise Http404
        if not is_admin and not visible_reviewer_assignments(
            Assignment.objects.filter(pk=assignment.pk)
        ).exists():
            raise Http404
        if not is_admin and request.user.review_field and assignment.paper.field != request.user.review_field:
            raise Http404
        review = getattr(assignment, "review", None)
        if review is None:
            raise Http404
        scores = {s.criterion_id: s.value for s in review.scores.all()}
        from reviews.services import criteria_for

        criteria = criteria_for(assignment.paper.kind, review)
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
                "limits": criteria_limits(assignment.paper.kind, criteria),
            },
        )
