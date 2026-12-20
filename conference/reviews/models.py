"""Review-domain models: papers, criteria, assignments, reviews and scores."""
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


def paper_document_path(instance, filename):
    ext = ("." + filename.rsplit(".", 1)[-1].lower()) if "." in filename else ""
    return f"papers/{uuid4().hex}{ext}"


class Paper(models.Model):
    class Kind(models.TextChoices):
        ORAL = "oral", "ارائه شفاهی"
        POSTER = "poster", "پوستر"

    code = models.CharField(max_length=30, unique=True, verbose_name="کد مقاله")
    title = models.CharField(max_length=300, verbose_name="عنوان مقاله")
    presenter_name = models.CharField(max_length=150, verbose_name="نام ارائه‌دهنده")
    corresponding_author = models.CharField(
        max_length=150, verbose_name="نویسنده مسئول"
    )
    field = models.CharField(max_length=150, db_index=True, verbose_name="حوزه موضوعی")
    kind = models.CharField(
        max_length=10, choices=Kind.choices, db_index=True, verbose_name="نوع ارائه"
    )
    session_hall = models.CharField(
        max_length=100, blank=True, verbose_name="سالن/نشست"
    )
    document = models.FileField(
        upload_to=paper_document_path,
        blank=True,
        verbose_name="فایل مقاله",
    )
    document_name = models.CharField(
        max_length=120,
        blank=True,
        verbose_name="نام فایل مقاله",
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="زمان ایجاد")

    class Meta:
        verbose_name = "مقاله"
        verbose_name_plural = "مقالات"
        ordering = ("code",)

    def __str__(self):
        return f"{self.code} - {self.title}"

    def clean(self):
        super().clean()
        if self.pk and Paper.objects.filter(
            pk=self.pk, assignments__review__isnull=False
        ).exclude(kind=self.kind).exists():
            raise ValidationError({"kind": "نوع ارائه پس از شروع داوری قابل تغییر نیست."})


class ReviewSection(models.Model):
    """A CSV import creates a closed window; legacy papers without one remain visible."""

    category = models.CharField(max_length=150, verbose_name="حوزه موضوعی")
    kind = models.CharField(max_length=10, choices=Paper.Kind.choices, verbose_name="نوع ارائه")
    is_open = models.BooleanField(default=False, verbose_name="باز برای داوران")

    class Meta:
        verbose_name = "بخش داوری"
        verbose_name_plural = "بخش‌های داوری"
        ordering = ("category", "kind")
        constraints = [models.UniqueConstraint(fields=("category", "kind"), name="unique_review_section")]

    def __str__(self):
        return f"{self.category} — {self.get_kind_display()}"


class Criterion(models.Model):
    class FormKind(models.TextChoices):
        ORAL = "oral", "شفاهی"
        POSTER = "poster", "پوستر"

    class Group(models.TextChoices):
        SPEAKER = "speaker", "سخنران"
        PUBLISHABILITY = "publishability", "قابلیت انتشار"
        GENERAL = "general", "عمومی"

    form_kind = models.CharField(
        max_length=10, choices=FormKind.choices, db_index=True, verbose_name="نوع فرم"
    )
    order = models.PositiveSmallIntegerField(verbose_name="ترتیب")
    text = models.CharField(max_length=300, verbose_name="متن معیار")
    max_score = models.PositiveSmallIntegerField(verbose_name="حداکثر امتیاز")
    group = models.CharField(
        max_length=20, choices=Group.choices, verbose_name="گروه"
    )
    is_active = models.BooleanField(default=True, verbose_name="فعال")

    class Meta:
        verbose_name = "معیار داوری"
        verbose_name_plural = "معیارهای داوری"
        ordering = ("form_kind", "order")
        constraints = [
            models.UniqueConstraint(
                fields=("form_kind", "order"), name="unique_criterion_order_per_form"
            )
        ]

    def __str__(self):
        return f"{self.get_form_kind_display()} - {self.order}. {self.text}"

    def final_score_count(self):
        return self.scores.filter(review__status=Review.Status.FINAL).count()

    def clean(self):
        super().clean()
        if self.form_kind and self.group and (
            (self.form_kind == self.FormKind.POSTER) != (self.group == self.Group.GENERAL)
        ):
            raise ValidationError("گروه معیار با نوع ارائه هم‌خوانی ندارد.")
        if self.pk and self.scores.exists():
            previous = Criterion.objects.get(pk=self.pk)
            if (previous.form_kind, previous.group) != (self.form_kind, self.group):
                raise ValidationError("نوع و گروه معیار دارای امتیاز قابل تغییر نیست.")
            if (
                self.max_score is not None
                and previous.max_score != self.max_score
                and (self.final_score_count() or self.scores.filter(value__gt=self.max_score).exists())
            ):
                raise ValidationError("حداکثر جدید با امتیازهای ثبت‌شده سازگار نیست.")


class Assignment(models.Model):
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="assignments",
        limit_choices_to={"role": "reviewer"},
        verbose_name="داور",
    )
    paper = models.ForeignKey(
        Paper, on_delete=models.CASCADE, related_name="assignments", verbose_name="مقاله"
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="زمان تخصیص")

    class Meta:
        verbose_name = "تخصیص داوری"
        verbose_name_plural = "تخصیص‌های داوری"
        ordering = ("paper__code",)
        constraints = [
            models.UniqueConstraint(
                fields=("reviewer", "paper"), name="unique_reviewer_paper"
            )
        ]

    def __str__(self):
        return f"{self.paper.code} → {self.reviewer.display_name}"

    def clean(self):
        super().clean()
        if self.pk and Assignment.objects.filter(pk=self.pk, review__isnull=False).exclude(
            reviewer_id=self.reviewer_id, paper_id=self.paper_id
        ).exists():
            raise ValidationError("پس از شروع داوری، تغییر مقاله یا داور مجاز نیست.")
        if (
            self.reviewer_id
            and self.paper_id
            and self.reviewer.review_field
            and self.paper.field != self.reviewer.review_field
        ):
            raise ValidationError("شاخهٔ مقاله با شاخهٔ داوری این داور هم‌خوانی ندارد.")

    @property
    def review_status(self):
        review = getattr(self, "review", None)
        return review.status if review else "not_started"


class Review(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "پیش‌نویس"
        FINAL = "final", "نهایی"

    class Publishability(models.TextChoices):
        A = "A", "A ـ مناسب برای دعوت به ارسال مقاله کامل و ورود به فرایند داوری مجله"
        B = "B", "B ـ مناسب برای دعوت به ارسال مقاله کامل، مشروط به اصلاحات جزئی"
        C = "C", "C ـ دارای ظرفیت انتشار، مشروط به تکمیل نتایج یا اصلاحات اساسی"
        D = "D", "D ـ در شرایط فعلی فاقد شرایط کافی برای پیشنهاد انتشار"

    class Standing(models.TextChoices):
        BEST_SPEAKER = "best_speaker", "نامزد سخنران برتر"
        BEST_POSTER = "best_poster", "شایسته انتخاب به‌عنوان پوستر برتر"
        HONORABLE = "honorable", "شایسته تقدیر"
        PARTICIPANT = (
            "participant",
            "واجد شرایط شرکت در رقابت، بدون پیشنهاد برای جایزه",
        )
        NOT_ELIGIBLE = "not_eligible", "فاقد شرایط لازم برای انتخاب"

    assignment = models.OneToOneField(
        Assignment,
        on_delete=models.CASCADE,
        related_name="review",
        verbose_name="تخصیص",
    )
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.DRAFT,
        db_index=True,
        verbose_name="وضعیت",
    )
    publishability = models.CharField(
        max_length=1,
        choices=Publishability.choices,
        blank=True,
        db_index=True,
        verbose_name="قابلیت انتشار",
    )
    standing = models.CharField(
        max_length=20, choices=Standing.choices, blank=True, verbose_name="ارزیابی نهایی"
    )
    strengths = models.TextField(blank=True, verbose_name="نقاط قوت")
    weaknesses = models.TextField(blank=True, verbose_name="نقاط ضعف و پیشنهادها")
    notes = models.TextField(blank=True, verbose_name="توضیحات تکمیلی")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="زمان ایجاد")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="آخرین ویرایش")
    finalized_at = models.DateTimeField(null=True, blank=True, verbose_name="زمان نهایی‌سازی")

    class Meta:
        verbose_name = "داوری"
        verbose_name_plural = "داوری‌ها"
        ordering = ("-updated_at",)

    def __str__(self):
        return f"داوری {self.assignment.paper.code} توسط {self.assignment.reviewer.display_name}"

    @property
    def is_final(self):
        return self.status == self.Status.FINAL

    @property
    def paper(self):
        return self.assignment.paper

    def totals(self):
        """Subtotals/total are ALWAYS computed from stored scores."""
        return compute_review_totals(self)


# Imported late to keep the module import graph simple.
from reviews.services import compute_review_totals  # noqa: E402


class Score(models.Model):
    review = models.ForeignKey(
        Review, on_delete=models.CASCADE, related_name="scores", verbose_name="داوری"
    )
    criterion = models.ForeignKey(
        Criterion,
        on_delete=models.PROTECT,
        related_name="scores",
        verbose_name="معیار",
    )
    value = models.IntegerField(verbose_name="امتیاز")

    class Meta:
        verbose_name = "امتیاز"
        verbose_name_plural = "امتیازها"
        constraints = [
            models.UniqueConstraint(
                fields=("review", "criterion"), name="unique_score_per_criterion"
            )
        ]

    def __str__(self):
        return f"{self.criterion.order}: {self.value}"

    def clean(self):
        super().clean()
        if self.criterion_id and self.value is not None:
            if self.value < 0 or self.value > self.criterion.max_score:
                raise ValidationError(
                    {
                        "value": (
                            f"امتیاز معیار «{self.criterion.text}» باید بین ۰ تا "
                            f"{self.criterion.max_score} باشد."
                        )
                    }
                )
        if (
            self.criterion_id
            and self.review_id
            and self.criterion.form_kind != self.review.assignment.paper.kind
        ):
            raise ValidationError({"criterion": "معیار با نوع فرم هم‌خوانی ندارد."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)


class SharedReviewAccess(models.Model):
    # A separate credential, never a Django user or an admin login.
    username = models.CharField(max_length=150)
    password = models.CharField(max_length=128)
    revision = models.UUIDField(default=uuid4, editable=False)


class SharedEntry(models.Model):
    kind = models.CharField(max_length=10, choices=Paper.Kind.choices)
    code = models.CharField(max_length=30)

    class Meta:
        ordering = ('kind', 'code')
        constraints = (models.UniqueConstraint(fields=('kind', 'code'), name='shared_review_entry_code'),)

    @property
    def capacity(self):
        return 2 if self.kind == Paper.Kind.ORAL else 1


class SharedReview(models.Model):
    entry = models.ForeignKey(SharedEntry, on_delete=models.PROTECT, related_name='forms')
    slot = models.PositiveSmallIntegerField()
    submission_session = models.UUIDField(editable=False)
    rubric = models.JSONField()
    answers = models.JSONField()
    total = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(fields=('entry', 'slot'), name='shared_review_slot'),
            models.UniqueConstraint(fields=('entry', 'submission_session'), name='shared_review_session'),
            models.CheckConstraint(condition=models.Q(slot__in=(1, 2)), name='shared_review_slot_range'),
        )
