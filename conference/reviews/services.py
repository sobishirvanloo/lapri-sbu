"""Domain rules that must never depend on the client.

- score validation and total computation
- finalization / reopening rules
- committee-facing aggregation and ranking
"""
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

ORAL_STANDING = ("best_speaker", "honorable", "not_eligible")
POSTER_STANDING = ("best_poster", "honorable", "participant", "not_eligible")


def compute_review_totals(review):
    """Return {'speaker', 'publishability', 'total'} from stored scores only."""
    groups = {"speaker": 0, "publishability": 0, "general": 0}
    for score in review.scores.select_related("criterion"):
        if not review.is_final and not score.criterion.is_active:
            continue
        groups[score.criterion.group] += score.value

    kind = review.assignment.paper.kind
    total = sum(groups.values())
    if kind == "oral":
        return {
            "speaker": groups["speaker"],
            "publishability": groups["publishability"],
            "total": total,
        }
    return {"speaker": None, "publishability": None, "total": groups["general"]}


def criteria_for(kind, review=None):
    from reviews.models import Criterion

    # A finalized form shows the rubric actually scored, including retired rows.
    if review is not None and review.is_final:
        return list(Criterion.objects.filter(scores__review=review).order_by("order"))
    return list(
        Criterion.objects.filter(form_kind=kind, is_active=True).order_by("order")
    )


def criteria_limits(kind, criteria=None):
    """Maximum attainable subtotals/total for a form kind."""
    if criteria is None:
        criteria = criteria_for(kind)
    if kind != "oral":
        return {
            "speaker": None,
            "publishability": None,
            "total": sum(criterion.max_score for criterion in criteria),
        }
    return {
        "speaker": sum(c.max_score for c in criteria if c.group == "speaker"),
        "publishability": sum(c.max_score for c in criteria if c.group == "publishability"),
        "total": sum(criterion.max_score for criterion in criteria),
    }


def standing_choices(kind):
    from reviews.models import Review

    allowed = ORAL_STANDING if kind == "oral" else POSTER_STANDING
    return [(value, label) for value, label in Review.Standing.choices if value in allowed]


def publishability_choices(kind):
    from reviews.models import Review

    if kind == "poster":
        return [
            ("A", "A ـ مناسب برای پیشنهاد انتشار در مجله، بدون نیاز به اصلاحات اساسی"),
            ("B", "B ـ مناسب برای پیشنهاد انتشار در مجله، مشروط به اصلاحات جزئی"),
            ("C", "C ـ دارای ظرفیت انتشار، مشروط به تکمیل نتایج یا اصلاحات اساسی"),
            ("D", "D ـ در شرایط فعلی فاقد شرایط کافی برای پیشنهاد انتشار"),
        ]
    return list(Review.Publishability.choices)


def sync_reviewer_branch_assignments(reviewer, *, kind=None):
    """Ensure a branch-scoped reviewer has assignments for all papers in their branch."""
    from reviews.models import Assignment, Paper

    branch = (getattr(reviewer, "review_field", "") or "").strip()
    if not branch:
        return
    papers = Paper.objects.filter(field=branch)
    if kind:
        papers = papers.filter(kind=kind)
    existing_ids = set(
        Assignment.objects.filter(reviewer=reviewer, paper__in=papers).values_list("paper_id", flat=True)
    )
    missing = [Assignment(reviewer=reviewer, paper_id=pid) for pid in papers.values_list("pk", flat=True) if pid not in existing_ids]
    if missing:
        Assignment.objects.bulk_create(missing, ignore_conflicts=True)


def visible_reviewer_assignments(queryset):
    """Closed imported categories cannot be read by any reviewer route."""
    from reviews.models import ReviewSection

    closed = ReviewSection.objects.filter(
        category=OuterRef("paper__field"), kind=OuterRef("paper__kind"), is_open=False,
    )
    return queryset.alias(_section_closed=Exists(closed)).filter(_section_closed=False)


def search_reviewer_assignments(queryset, params):
    """AND independent metadata fields; free-text matches any listed field."""
    columns = {
        "code": "paper__code__icontains",
        "title": "paper__title__icontains",
        "presenter": "paper__presenter_name__icontains",
        "author": "paper__corresponding_author__icontains",
        "field": "paper__field__icontains",
        "hall": "paper__session_hall__icontains",
    }
    for key, lookup in columns.items():
        value = params.get(key, "").strip()[:150]
        if value:
            queryset = queryset.filter(**{lookup: value})
    text = params.get("q", "").strip()[:150]
    if text:
        any_field = Q()
        for lookup in columns.values():
            any_field |= Q(**{lookup: text})
        queryset = queryset.filter(any_field)
    return queryset


def reviewer_assignments(reviewer, *, kind=None):
    """Return assignments visible to a reviewer, strictly scoped by their branch if set."""
    from reviews.models import Assignment

    sync_reviewer_branch_assignments(reviewer, kind=kind)
    qs = visible_reviewer_assignments(
        Assignment.objects.filter(reviewer=reviewer).select_related("paper", "review")
    )
    branch = (getattr(reviewer, "review_field", "") or "").strip()
    if branch:
        qs = qs.filter(paper__field=branch)
    if kind:
        qs = qs.filter(paper__kind=kind)
    return qs.order_by("paper__kind", "paper__code")


def export_reviewer_assignments(request, assignments, export_fmt, *, kind=None):
    """Build a CSV or PDF export for a single reviewer's own assignments."""
    from accounts.templatetags.fa import jdate
    from audit.exports import csv_response, pdf_response
    from audit.models import AuditLog
    from audit.utils import log_event

    headers = [
        "کد مقاله",
        "عنوان مقاله",
        "نوع ارائه",
        "حوزه",
        "ارائه‌دهنده",
        "وضعیت داوری",
        "امتیاز سخنران",
        "امتیاز قابلیت انتشار",
        "امتیاز کل",
        "قابلیت انتشار",
        "ارزیابی نهایی",
        "زمان ثبت نهایی",
    ]
    rows = []
    for assignment in assignments:
        paper = assignment.paper
        review = getattr(assignment, "review", None)
        totals = review.totals() if review else {"speaker": "", "publishability": "", "total": ""}
        status_label = review.get_status_display() if review else "شروع نشده"
        rows.append([
            paper.code,
            paper.title,
            paper.get_kind_display(),
            paper.field,
            paper.presenter_name,
            status_label,
            totals["speaker"] if totals["speaker"] is not None else "—",
            totals["publishability"] if totals["publishability"] is not None else "—",
            totals["total"] if totals["total"] != "" else "—",
            review.get_publishability_display() if review and review.publishability else "—",
            review.get_standing_display() if review and review.standing else "—",
            jdate(review.finalized_at, "%Y/%m/%d") if review and review.finalized_at else "—",
        ])

    log_event(
        event=AuditLog.Event.EXPORT,
        area="reviewer",
        user=request.user,
        request=request,
        object_repr=f"reviewer own reviews ({kind or 'all'})",
        details={"format": export_fmt, "rows": len(rows)},
    )
    suffix = kind or "all"
    if export_fmt == "pdf":
        title = "خروجی داوری‌های من"
        if kind == "oral":
            title += " — ارائه‌های شفاهی"
        elif kind == "poster":
            title += " — پوسترها"
        return pdf_response(f"my-reviews-{suffix}.pdf", headers, rows, title=title)
    return csv_response(f"my-reviews-{suffix}.csv", headers, rows)


def lock_reviewer_access(reviewer_id, paper_field=None, paper_kind=None):
    """Serialize a review write with access changes, inside its transaction."""
    from accounts.models import User

    reviewer = (
        User.objects.select_for_update()
        .filter(pk=reviewer_id, role=User.Roles.REVIEWER, is_active=True, is_superuser=False)
        .first()
    )
    if reviewer is None:
        raise PermissionDenied("دسترسی داوری این حساب فعال نیست.")
    if paper_field is not None and reviewer.review_field and reviewer.review_field != paper_field:
        raise PermissionDenied("این مقاله در شاخهٔ داوری شما نیست.")
    if paper_field is not None and paper_kind is not None:
        from reviews.models import ReviewSection
        if ReviewSection.objects.filter(category=paper_field, kind=paper_kind, is_open=False).exists():
            raise PermissionDenied("این بخش داوری هنوز برای داوران باز نیست.")


@transaction.atomic
def finalize_review(review):
    """Enforce the finalization rules server-side, then lock the review."""
    from reviews.models import Review, Score

    lock_reviewer_access(review.assignment.reviewer_id, paper_field=review.assignment.paper.field,
                         paper_kind=review.assignment.paper.kind)
    kind = review.assignment.paper.kind
    criteria = criteria_for(kind)
    if not criteria:
        raise ValidationError("برای ثبت نهایی حداقل یک معیار فعال لازم است.")
    scored = set(review.scores.values_list("criterion_id", flat=True))
    missing = [c for c in criteria if c.pk not in scored]
    if missing:
        raise ValidationError("برای ثبت نهایی، امتیاز همه‌ی معیارها لازم است.")

    if review.publishability not in Review.Publishability.values:
        raise ValidationError("انتخاب گزینه‌ی قابلیت انتشار الزامی است.")
    if review.standing not in dict(standing_choices(kind)):
        raise ValidationError("انتخاب ارزیابی نهایی الزامی است.")
    if kind == "oral":
        if not (review.strengths or "").strip():
            raise ValidationError("ثبت نقاط قوت برای فرم شفاهی الزامی است.")
        if not (review.weaknesses or "").strip():
            raise ValidationError("ثبت نقاط ضعف و پیشنهادهای اصلاحی الزامی است.")

    # An inactive draft score is not part of the rubric being finalized.
    review.scores.exclude(criterion_id__in=[c.pk for c in criteria]).delete()
    for score in Score.objects.filter(review=review).select_related("criterion", "review__assignment__paper"):
        score.full_clean()

    review.status = Review.Status.FINAL
    review.finalized_at = timezone.now()
    review.save(update_fields=["status", "finalized_at", "updated_at"])


def reopen_review(review):
    from reviews.models import Review

    review.status = Review.Status.DRAFT
    review.finalized_at = None
    review.save(update_fields=["status", "finalized_at", "updated_at"])


# ---------------------------------------------------------------------------
# Committee results / ranking
# ---------------------------------------------------------------------------
def rank_value(row):
    """DEFAULT RANKING RULE: average over FINAL reviews.

    For oral papers the ranking metric is the average *speaker* subtotal
    (criteria 1-12); for posters it is the average total. To change the rule
    the scientific committee agrees on, change ONLY this function (and the
    ``sort`` key below) - nothing else in the project needs to know.
    """
    if row["kind"] == "oral":
        return row["avg_speaker"] or 0
    return row["avg_total"] or 0


def paper_results(kind, field=None, hall=None):
    """Aggregate FINAL reviews per paper and rank them."""
    from reviews.models import Criterion, Paper, Review

    papers = Paper.objects.filter(kind=kind)
    if field:
        papers = papers.filter(field=field)
    if hall:
        papers = papers.filter(session_hall=hall)

    papers = papers.prefetch_related("assignments__review__scores__criterion")

    rows = []
    for paper in papers:
        finals = []
        for assignment in paper.assignments.all():
            review = getattr(assignment, "review", None)
            if review is not None and review.status == Review.Status.FINAL:
                finals.append(review)

        totals = [compute_review_totals(review) for review in finals]
        count = len(totals)
        avg_speaker = (
            round(sum(t["speaker"] for t in totals if t["speaker"] is not None) / count, 2)
            if count and kind == "oral"
            else None
        )
        avg_pub = (
            round(
                sum(t["publishability"] for t in totals if t["publishability"] is not None)
                / count,
                2,
            )
            if count and kind == "oral"
            else None
        )
        avg_total = round(sum(t["total"] for t in totals) / count, 2) if count else None

        grade_counts = {grade: 0 for grade in ("A", "B", "C", "D")}
        standing_counts = {}
        standing_labels = dict(Review.Standing.choices)
        for review in finals:
            if review.publishability in grade_counts:
                grade_counts[review.publishability] += 1
            if review.standing:
                label = standing_labels.get(review.standing, review.standing)
                standing_counts[label] = standing_counts.get(label, 0) + 1

        rows.append(
            {
                "paper": paper,
                "kind": kind,
                "review_count": count,
                "avg_speaker": avg_speaker,
                "avg_publishability": avg_pub,
                "avg_total": avg_total,
                "grade_counts": grade_counts,
                "standing_counts": standing_counts,
            }
        )

    # A zero is an actual assessment, unlike a missing review.
    rows.sort(key=lambda row: (bool(row["review_count"]), rank_value(row)), reverse=True)
    for position, row in enumerate(rows, start=1):
        row["rank"] = position if row["review_count"] else None

    fields = list(
        Paper.objects.filter(kind=kind)
        .order_by("field")
        .values_list("field", flat=True)
        .distinct()
    )
    halls = list(
        Paper.objects.filter(kind=kind)
        .exclude(session_hall="")
        .order_by("session_hall")
        .values_list("session_hall", flat=True)
        .distinct()
    )

    return {
        "kind": kind,
        "rows": rows,
        "fields": fields,
        "halls": halls,
        "review_count": sum(row["review_count"] for row in rows),
        "criteria_count": Criterion.objects.filter(form_kind=kind, is_active=True).count(),
    }
