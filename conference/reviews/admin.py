"""Reviewer administration: papers, criteria, assignments, reviews, results."""
from django import forms
from django.contrib import admin, messages
from django.contrib.admin.helpers import ACTION_CHECKBOX_NAME
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.urls import path

from accounts.models import User
from admin_sites import reviewer_admin_site
from audit.admin_mixins import AuditAdminMixin, CsvExportMixin
from audit.exports import csv_response, pdf_response, xlsx_response
from audit.models import AuditLog
from audit.utils import log_event
from reviews.bulk_upload import BulkUploadError, import_category_papers
from reviews.models import Assignment, Criterion, Paper, Review, ReviewSection, Score
from reviews.services import paper_results, reopen_review, sync_reviewer_branch_assignments


class AssignReviewerForm(forms.Form):
    reviewer = forms.ModelChoiceField(
        queryset=User.objects.filter(role=User.Roles.REVIEWER, is_active=True),
        label="داور",
        empty_label="--- انتخاب داور ---",
    )


class BulkPaperUploadForm(forms.Form):
    category = forms.CharField(
        max_length=150,
        label="دسته موضوعی (شاخه)",
        help_text="تمام مقالات این بارگذاری و داور انتخاب‌شده به این دسته موضوعی متصل می‌شوند.",
    )
    kind = forms.ChoiceField(
        choices=Paper.Kind.choices,
        initial=Paper.Kind.ORAL,
        label="نوع ارائهٔ پیش‌فرض",
    )
    reviewer = forms.ModelChoiceField(
        queryset=User.objects.filter(role=User.Roles.REVIEWER, is_active=True).order_by("username"),
        required=False,
        label="تخصیص به داور (اختیاری)",
        empty_label="--- فقط همگام‌سازی خودکار با داوران این شاخه ---",
    )
    zip_file = forms.FileField(
        label="فایل فشرده مقالات (ZIP)",
        help_text="حاوی فایل‌های PDF یا Word (.doc / .docx) با نام دقیق «شماره مقاله» (مثال: 1024.pdf).",
    )
    metadata_file = forms.FileField(
        label="فایل متادیتا (Excel .xlsx یا CSV UTF-8)",
        help_text="ستون‌های فارسی: ردیف، شماره مقاله، عنوان مقاله، نویسندگان.",
    )


class ProtectFinalReviewsMixin:
    """Do not let a cascading admin deletion silently erase final reviews."""

    def _has_finals(self, queryset):
        return queryset.filter(**{self.review_status_lookup: Review.Status.FINAL}).exists()

    def has_delete_permission(self, request, obj=None):
        if obj is not None and self._has_finals(self.model.objects.filter(pk=obj.pk)):
            return False
        return super().has_delete_permission(request, obj)

    def delete_queryset(self, request, queryset):
        if self._has_finals(queryset):
            raise PermissionDenied("حذف موارد دارای داوری نهایی مجاز نیست.")
        super().delete_queryset(request, queryset)


@admin.register(Paper, site=reviewer_admin_site)
class PaperAdmin(ProtectFinalReviewsMixin, AuditAdminMixin, CsvExportMixin, admin.ModelAdmin):
    review_status_lookup = "assignments__review__status"
    list_display = (
        "code",
        "title",
        "kind",
        "field",
        "presenter_name",
        "session_hall",
        "reviewer_count",
        "created_at_jalali",
    )
    list_filter = ("kind", "field", "session_hall")
    search_fields = ("code", "title", "presenter_name", "corresponding_author")
    date_hierarchy = "created_at"
    ordering = ("code",)
    list_per_page = 50
    actions = ("export_csv", "assign_to_reviewer")
    csv_columns = (
        ("کد مقاله", "code"),
        ("عنوان", "title"),
        ("نوع", "get_kind_display"),
        ("حوزه", "field"),
        ("ارائه‌دهنده", "presenter_name"),
        ("نویسنده مسئول", "corresponding_author"),
        ("سالن", "session_hall"),
    )
    csv_filename = "papers.csv"

    @admin.display(description="تعداد داور")
    def reviewer_count(self, obj):
        return obj.assignments.count()

    @admin.display(description="زمان ایجاد", ordering="created_at")
    def created_at_jalali(self, obj):
        from accounts.templatetags.fa import jdate

        return jdate(obj.created_at, "%Y/%m/%d")

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        for reviewer in User.objects.filter(
            role=User.Roles.REVIEWER, is_active=True, review_field=obj.field
        ):
            sync_reviewer_branch_assignments(reviewer)

    @admin.action(description="تخصیص مقالات انتخاب‌شده به یک داور")
    def assign_to_reviewer(self, request, queryset):
        if request.POST.get("apply") == "1":
            form = AssignReviewerForm(request.POST)
            if form.is_valid():
                reviewer = form.cleaned_data["reviewer"]
                eligible = (
                    queryset.filter(field=reviewer.review_field)
                    if reviewer.review_field
                    else queryset
                )
                skipped = queryset.count() - eligible.count()
                created = 0
                for paper in eligible:
                    _obj, was_created = Assignment.objects.get_or_create(
                        reviewer=reviewer, paper=paper
                    )
                    created += int(was_created)
                log_event(
                    event=AuditLog.Event.ADMIN_ADD,
                    area="reviewer",
                    user=request.user,
                    request=request,
                    object_repr=f"assignments for {reviewer.get_username()}",
                    details={
                        "reviewer": reviewer.get_username(),
                        "papers": list(eligible.values_list("code", flat=True)),
                        "created": created,
                        "skipped_other_branch": skipped,
                    },
                )
                self.message_user(
                    request,
                    f"{created} تخصیص جدید ایجاد شد (تکراری‌ها نادیده گرفته شدند).",
                    messages.SUCCESS,
                )
                if skipped:
                    self.message_user(
                        request,
                        f"{skipped} مقاله به‌دلیل عدم تطابق با شاخهٔ داور ({reviewer.review_field}) تخصیص داده نشد.",
                        messages.WARNING,
                    )
                return None
        else:
            form = AssignReviewerForm()

        context = {
            **self.admin_site.each_context(request),
            "title": "تخصیص مقالات به داور",
            "queryset": queryset,
            "form": form,
            "action": "assign_to_reviewer",
            "action_checkbox_name": ACTION_CHECKBOX_NAME,
            "opts": self.model._meta,
        }
        return TemplateResponse(request, "admin/assign_selected.html", context)

    def get_urls(self):
        custom = [
            path(
                "bulk-upload/",
                self.admin_site.admin_view(self.bulk_upload_view),
                name="reviews_paper_bulk_upload",
            ),
            path(
                "<int:pk>/download/",
                self.admin_site.admin_view(self.download_view),
                name="reviews_paper_download",
            ),
        ]
        return custom + super().get_urls()

    def bulk_upload_view(self, request):
        if not self.has_add_permission(request):
            raise PermissionDenied
        upload_errors = []
        if request.method == "POST":
            form = BulkPaperUploadForm(request.POST, request.FILES)
            if form.is_valid():
                try:
                    created, updated, total = import_category_papers(
                        category=form.cleaned_data["category"],
                        kind=form.cleaned_data["kind"],
                        zip_file=form.cleaned_data["zip_file"],
                        metadata_file=form.cleaned_data["metadata_file"],
                        reviewer=form.cleaned_data["reviewer"],
                    )
                except BulkUploadError as exc:
                    upload_errors = exc.errors
                    messages.error(request, "خطا در اعتبارسنجی فایل‌ها؛ هیچ مقاله‌ای ثبت نشد.")
                else:
                    log_event(
                        event=AuditLog.Event.ADMIN_ADD,
                        area="reviewer",
                        user=request.user,
                        request=request,
                        object_repr=f"bulk papers ({form.cleaned_data['category']})",
                        details={"created": created, "updated": updated, "total": total},
                    )
                    messages.success(
                        request,
                        f"بارگذاری گروهی با موفقیت انجام شد: {created} مقاله جدید و {updated} مقاله به‌روزرسانی شد.",
                    )
                    return redirect("reviewer_admin:reviews_paper_changelist")
        else:
            form = BulkPaperUploadForm()

        return TemplateResponse(
            request,
            "admin/bulk_upload_papers.html",
            {
                **self.admin_site.each_context(request),
                "title": "بارگذاری گروهی مقالات (ZIP + اکسل/CSV)",
                "form": form,
                "upload_errors": upload_errors,
                "opts": self.model._meta,
            },
        )

    def download_view(self, request, pk):
        if not self.has_view_permission(request):
            raise PermissionDenied
        paper = get_object_or_404(Paper, pk=pk)
        if not paper.document:
            raise Http404("فایلی برای این مقاله بارگذاری نشده است.")
        response = FileResponse(
            paper.document.open("rb"),
            as_attachment=True,
            filename=paper.document_name or paper.document.name.rsplit("/", 1)[-1],
        )
        response["X-Content-Type-Options"] = "nosniff"
        return response


@admin.register(ReviewSection, site=reviewer_admin_site)
class ReviewSectionAdmin(AuditAdminMixin, admin.ModelAdmin):
    list_display = ("category", "kind", "is_open")
    list_filter = ("kind", "is_open")
    search_fields = ("category",)
    list_editable = ("is_open",)
    fields = ("category", "kind", "is_open")

    def get_readonly_fields(self, request, obj=None):
        return ("category", "kind") if obj else ()

    def has_delete_permission(self, request, obj=None):
        # A deleted section would implicitly expose the archived papers.
        return False


@admin.register(Criterion, site=reviewer_admin_site)
class CriterionAdmin(AuditAdminMixin, CsvExportMixin, admin.ModelAdmin):
    list_display = (
        "form_kind",
        "order",
        "text",
        "group",
        "max_score",
        "is_active",
        "final_score_count",
    )
    list_filter = ("form_kind", "group", "is_active")
    search_fields = ("text",)
    ordering = ("form_kind", "order")
    list_per_page = 50
    list_editable = ("is_active",)
    actions = ("export_csv",)
    csv_columns = (
        ("فرم", "get_form_kind_display"),
        ("ترتیب", "order"),
        ("متن", "text"),
        ("گروه", "get_group_display"),
        ("حداکثر", "max_score"),
        ("فعال", lambda o: "بله" if o.is_active else "خیر"),
    )
    csv_filename = "criteria.csv"

    @admin.display(description="امتیاز نهایی ثبت‌شده")
    def final_score_count(self, obj):
        return obj.final_score_count()

    def has_delete_permission(self, request, obj=None):
        # ``Score.criterion`` is PROTECT, so deleting a criterion that is used
        # by any review (draft or final) would raise ProtectedError. Refuse it
        # explicitly instead of returning a 500 from the admin.
        if obj is not None and obj.scores.exists():
            return False
        return super().has_delete_permission(request, obj)

    def delete_model(self, request, obj):
        if obj.scores.exists():
            self.message_user(
                request,
                "این معیار امتیاز ثبت‌شده دارد و قابل حذف نیست؛ "
                "برای توقف استفاده از آن، «فعال» را بردارید.",
                messages.ERROR,
            )
            return
        super().delete_model(request, obj)

    def delete_queryset(self, request, queryset):
        protected = queryset.filter(scores__isnull=False).distinct()
        if protected.exists():
            self.message_db_error(request, protected)
            queryset = queryset.exclude(pk__in=protected.values_list("pk", flat=True))
        super().delete_queryset(request, queryset)

    def message_db_error(self, request, protected):
        names = ", ".join(str(obj) for obj in protected[:5])
        self.message_user(
            request,
            f"برخی معیارها امتیاز ثبت‌شده دارند و حذف نشدند: {names}",
            messages.ERROR,
        )


@admin.register(Assignment, site=reviewer_admin_site)
class AssignmentAdmin(ProtectFinalReviewsMixin, AuditAdminMixin, CsvExportMixin, admin.ModelAdmin):
    review_status_lookup = "review__status"
    list_display = ("paper", "reviewer", "paper_kind", "review_status", "created_at_jalali")
    list_filter = ("paper__kind", "reviewer")
    search_fields = ("paper__code", "paper__title", "reviewer__username")
    date_hierarchy = "created_at"
    ordering = ("paper__code",)
    list_per_page = 50
    autocomplete_fields = ("reviewer", "paper")
    actions = ("export_csv",)
    csv_columns = (
        ("کد مقاله", lambda o: o.paper.code),
        ("نوع", lambda o: o.paper.get_kind_display()),
        ("داور", lambda o: o.reviewer.get_username()),
        ("وضعیت", "review_status"),
        ("زمان تخصیص", "created_at"),
    )
    csv_filename = "assignments.csv"

    @admin.display(description="نوع", ordering="paper__kind")
    def paper_kind(self, obj):
        return obj.paper.get_kind_display()

    @admin.display(description="زمان تخصیص", ordering="created_at")
    def created_at_jalali(self, obj):
        from accounts.templatetags.fa import jdate

        return jdate(obj.created_at, "%Y/%m/%d")


class ScoreInline(admin.TabularInline):
    model = Score
    extra = 0
    can_delete = False
    fields = ("criterion", "value")
    readonly_fields = ("criterion", "value")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Review, site=reviewer_admin_site)
class ReviewAdmin(AuditAdminMixin, CsvExportMixin, admin.ModelAdmin):
    list_display = (
        "paper_code",
        "paper_kind",
        "reviewer",
        "status",
        "speaker_subtotal",
        "publishability_subtotal",
        "total_score",
        "publishability",
        "standing",
        "updated_at_jalali",
    )
    list_filter = (
        "assignment__paper__kind",
        "assignment__reviewer",
        "status",
        "publishability",
        "standing",
        "assignment__paper__field",
        "assignment__paper__session_hall",
    )
    search_fields = (
        "assignment__paper__code",
        "assignment__paper__title",
        "assignment__reviewer__username",
        "assignment__reviewer__first_name",
        "assignment__reviewer__last_name",
    )
    date_hierarchy = "updated_at"
    ordering = ("-updated_at",)
    list_per_page = 50
    inlines = (ScoreInline,)
    actions = ("export_csv", "reopen_reviews")
    csv_columns = (
        ("کد مقاله", lambda o: o.assignment.paper.code),
        ("نوع", lambda o: o.assignment.paper.get_kind_display()),
        ("داور", lambda o: o.assignment.reviewer.get_username()),
        ("وضعیت", "get_status_display"),
        ("جمع سخنران", lambda o: o.totals()["speaker"]),
        ("جمع قابلیت انتشار", lambda o: o.totals()["publishability"]),
        ("جمع کل", lambda o: o.totals()["total"]),
        ("قابلیت انتشار", "get_publishability_display"),
        ("ارزیابی نهایی", "get_standing_display"),
        ("زمان", "updated_at"),
    )
    csv_filename = "reviews.csv"

    readonly_fields = (
        "assignment",
        "status",
        "publishability",
        "standing",
        "strengths",
        "weaknesses",
        "notes",
        "created_at",
        "updated_at",
        "finalized_at",
        "speaker_subtotal",
        "publishability_subtotal",
        "total_score",
    )

    def get_fields(self, request, obj=None):
        return self.readonly_fields

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    # ---- display helpers -------------------------------------------------
    @admin.display(description="کد مقاله", ordering="assignment__paper__code")
    def paper_code(self, obj):
        return obj.assignment.paper.code

    @admin.display(description="نوع", ordering="assignment__paper__kind")
    def paper_kind(self, obj):
        return obj.assignment.paper.get_kind_display()

    @admin.display(description="داور", ordering="assignment__reviewer__username")
    def reviewer(self, obj):
        return obj.assignment.reviewer.display_name

    @admin.display(description="جمع سخنران")
    def speaker_subtotal(self, obj):
        value = obj.totals()["speaker"]
        return "—" if value is None else value

    @admin.display(description="جمع قابلیت انتشار")
    def publishability_subtotal(self, obj):
        value = obj.totals()["publishability"]
        return "—" if value is None else value

    @admin.display(description="جمع کل")
    def total_score(self, obj):
        return obj.totals()["total"]

    @admin.display(description="زمان", ordering="updated_at")
    def updated_at_jalali(self, obj):
        from accounts.templatetags.fa import jdate

        return jdate(obj.updated_at)

    @admin.action(description="بازگشایی داوری نهایی برای ویرایش داور")
    def reopen_reviews(self, request, queryset):
        count = 0
        for review in queryset.filter(status=Review.Status.FINAL):
            reopen_review(review)
            count += 1
            log_event(
                event=AuditLog.Event.REVIEW_REOPENED,
                area="reviewer",
                user=request.user,
                request=request,
                object_repr=str(review.assignment.paper),
                details={"paper_code": review.assignment.paper.code},
            )
        self.message_user(
            request, f"{count} داوری بازگشایی شد.", messages.SUCCESS
        )

    # ---- results page ----------------------------------------------------
    def get_urls(self):
        urls = super().get_urls()
        custom = [
            path(
                "all-reviews/",
                self.admin_site.admin_view(self.all_reviews_view),
                name="reviews_review_all_reviews",
            ),
            path(
                "results/",
                self.admin_site.admin_view(self.results_view),
                name="reviews_review_results",
            ),
        ]
        return custom + urls

    def all_reviews_view(self, request):
        """One row per saved form, including draft scores and narrative answers."""
        if not self.has_view_permission(request):
            raise PermissionDenied
        reviews = Review.objects.select_related(
            "assignment__paper", "assignment__reviewer"
        ).prefetch_related("scores__criterion").order_by("-updated_at", "-pk")
        kind = request.GET.get("kind", "")
        field = request.GET.get("field", "").strip()[:150]
        status = request.GET.get("status", "")
        if kind in Paper.Kind.values:
            reviews = reviews.filter(assignment__paper__kind=kind)
        if field:
            reviews = reviews.filter(assignment__paper__field=field)
        if status in Review.Status.values:
            reviews = reviews.filter(status=status)
        export = request.GET.get("export", "")
        if export in ("csv", "xlsx"):
            criteria = list(Criterion.objects.order_by("form_kind", "order", "pk"))
            headers = [
                "کد مقاله", "عنوان", "نوع ارائه", "حوزه", "سالن/نشست", "ارائه‌دهنده",
                "نویسنده مسئول", "داور", "وضعیت", "جمع سخنران", "جمع قابلیت انتشار",
                "جمع کل", "قابلیت انتشار", "ارزیابی نهایی", "نقاط قوت", "نقاط ضعف",
                "توضیحات تکمیلی", "زمان نهایی‌سازی",
            ] + [criterion.text for criterion in criteria]
            rows = []
            for review in reviews:
                paper = review.assignment.paper
                totals = review.totals()
                scores = {score.criterion_id: score.value for score in review.scores.all()}
                rows.append([
                    paper.code, paper.title, paper.get_kind_display(), paper.field,
                    paper.session_hall, paper.presenter_name, paper.corresponding_author,
                    review.assignment.reviewer.display_name, review.get_status_display(),
                    totals["speaker"], totals["publishability"], totals["total"],
                    review.get_publishability_display() if review.publishability else "",
                    review.get_standing_display() if review.standing else "",
                    review.strengths, review.weaknesses, review.notes,
                    review.finalized_at.isoformat() if review.finalized_at else "",
                ] + [scores.get(criterion.pk, "") for criterion in criteria])
            log_event(
                event=AuditLog.Event.EXPORT, area="reviewer", user=request.user,
                request=request, object_repr="individual reviews",
                details={"format": export, "rows": len(rows)},
            )
            filename = f"all-reviews.{export}"
            if export == "csv":
                return csv_response(filename, headers, rows)
            return xlsx_response(filename, headers, rows, sheet_title="reviews")

        page = Paginator(reviews, 50).get_page(request.GET.get("page"))
        return TemplateResponse(request, "admin/reviews_all.html", {
            **self.admin_site.each_context(request),
            "title": "تمام فرم‌های داوری",
            "opts": self.model._meta,
            "page": page,
            "kind": kind,
            "field": field,
            "status": status,
            "fields": Paper.objects.order_by("field").values_list("field", flat=True).distinct(),
        })

    def results_view(self, request):
        if not self.has_view_permission(request):
            raise PermissionDenied

        kind = request.GET.get("kind", "oral")
        if kind not in {"oral", "poster"}:
            kind = "oral"
        field = request.GET.get("field", "").strip()
        hall = request.GET.get("hall", "").strip()

        data = paper_results(kind, field=field or None, hall=hall or None)

        export = request.GET.get("export")
        if export in {"csv", "xlsx", "pdf"}:
            headers = [
                "رتبه",
                "کد مقاله",
                "عنوان",
                "حوزه",
                "سالن",
                "تعداد داوری نهایی",
                "میانگین جمع سخنران",
                "میانگین قابلیت انتشار",
                "میانگین جمع کل",
                "تعداد A",
                "تعداد B",
                "تعداد C",
                "تعداد D",
            ]
            rows = []
            for row in data["rows"]:
                rows.append(
                    [
                        row["rank"],
                        row["paper"].code,
                        row["paper"].title,
                        row["paper"].field,
                        row["paper"].session_hall,
                        row["review_count"],
                        row["avg_speaker"],
                        row["avg_publishability"],
                        row["avg_total"],
                        row["grade_counts"]["A"],
                        row["grade_counts"]["B"],
                        row["grade_counts"]["C"],
                        row["grade_counts"]["D"],
                    ]
                )
            log_event(
                event=AuditLog.Event.EXPORT,
                area="reviewer",
                user=request.user,
                request=request,
                object_repr=f"results {kind}",
                details={"format": export, "rows": len(rows)},
            )
            filename = f"results-{kind}.{export}"
            if export == "csv":
                return csv_response(filename, headers, rows)
            if export == "pdf":
                title = "نتایج داوری — ارائه‌های شفاهی" if kind == "oral" else "نتایج داوری — پوسترها"
                return pdf_response(filename, headers, rows, title=title)
            return xlsx_response(filename, headers, rows, sheet_title=f"results-{kind}")

        context = {
            **self.admin_site.each_context(request),
            "title": "نتایج داوری",
            "kind": kind,
            "kind_label": "ارائه‌های شفاهی" if kind == "oral" else "پوسترها",
            "data": data,
            "field": field,
            "hall": hall,
            "opts": self.model._meta,
        }
        return TemplateResponse(request, "admin/reviews_results.html", context)
