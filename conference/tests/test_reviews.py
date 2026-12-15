"""Tests 4 and 5: score validation, server-side totals, finalization lock."""
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from audit.models import AuditLog
from reviews.forms import build_review_form
from reviews.models import Assignment, Criterion, Review, Score
from tests.helpers import (
    assign,
    make_paper,
    make_reviewer,
    make_staff_admin,
    seed,
)
from reviews.services import criteria_limits


class ReviewFormTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.reviewer = make_reviewer()
        cls.paper = make_paper()
        cls.assignment = assign(cls.reviewer, cls.paper)
        cls.criteria = list(
            Criterion.objects.filter(form_kind="oral", is_active=True).order_by("order")
        )

    def setUp(self):
        self.client.force_login(self.reviewer)
        self.url = f"/reviewer/oral/{self.assignment.pk}/"
        self.review, _ = Review.objects.get_or_create(assignment=self.assignment)

    def _payload(self, action="draft", **overrides):
        data = {"action": action}
        for criterion in self.criteria:
            data[f"score_{criterion.pk}"] = str(criterion.max_score)
        data.update(
            {
                "publishability": "A",
                "standing": "best_speaker",
                "strengths": "نقاط قوت نمونه",
                "weaknesses": "نقاط ضعف نمونه",
                "notes": "",
            }
        )
        data.update(overrides)
        return data

    def test_score_above_max_is_rejected(self):
        criterion = self.criteria[0]
        response = self.client.post(
            self.url, self._payload(score=criterion.max_score + 5, **{f"score_{criterion.pk}": str(criterion.max_score + 5)})
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "بیشتر از")
        self.assertFalse(Score.objects.filter(review=self.review).exists())

    def test_negative_score_is_rejected(self):
        criterion = self.criteria[1]
        response = self.client.post(
            self.url, self._payload(**{f"score_{criterion.pk}": "-3"})
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "کمتر از")
        self.assertFalse(Score.objects.filter(review=self.review).exists())

    def test_non_integer_score_is_rejected(self):
        criterion = self.criteria[2]
        response = self.client.post(
            self.url, self._payload(**{f"score_{criterion.pk}": "abc"})
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "عدد صحیح")
        self.assertFalse(Score.objects.filter(review=self.review).exists())

    def test_persian_digits_are_accepted(self):
        criterion = self.criteria[0]
        response = self.client.post(
            self.url, self._payload(**{f"score_{criterion.pk}": "۵"})
        )
        self.assertEqual(response.status_code, 302)
        score = Score.objects.get(review=self.review, criterion=criterion)
        self.assertEqual(score.value, 5)

    def test_client_total_is_ignored(self):
        response = self.client.post(
            self.url,
            self._payload(action="final", total="999", grand_total="999"),
        )
        self.assertEqual(response.status_code, 302)
        self.review.refresh_from_db()
        self.assertEqual(self.review.status, Review.Status.FINAL)
        limits = criteria_limits("oral")
        self.assertEqual(self.review.totals()["total"], limits["total"])
        self.assertEqual(self.review.totals()["total"], 100)
        self.assertEqual(self.review.totals()["speaker"], 80)
        self.assertEqual(self.review.totals()["publishability"], 20)

    def test_draft_can_be_saved_partially(self):
        criterion = self.criteria[0]
        response = self.client.post(
            self.url,
            {"action": "draft", f"score_{criterion.pk}": "7"},
        )
        self.assertEqual(response.status_code, 302)
        self.review.refresh_from_db()
        self.assertEqual(self.review.status, Review.Status.DRAFT)
        self.assertEqual(
            Score.objects.get(review=self.review, criterion=criterion).value, 7
        )

    def test_draft_restored_after_redirect_with_zero_scores_and_comments(self):
        key = f"score_{self.criteria[0].pk}"
        payload = self._payload(notes="بازبینی", **{key: "۰"})
        response = self.client.post(self.url, payload, follow=True)
        form = response.context["form"]
        self.assertEqual(form[key].value(), 0)
        for name in ("strengths", "weaknesses", "notes", "publishability", "standing"):
            self.assertEqual(form[name].value(), payload[name])

    def test_partial_update_preserves_omitted_fields_but_clears_explicit_blank(self):
        self.client.post(self.url, self._payload(notes="keep"))
        field = f"score_{self.criteria[0].pk}"
        self.client.post(self.url, {"action": "draft", field: ""})
        self.review.refresh_from_db()
        self.assertEqual(self.review.notes, "keep")
        self.assertEqual(self.review.scores.count(), len(self.criteria) - 1)
        self.assertFalse(self.review.scores.filter(criterion=self.criteria[0]).exists())
        entry = AuditLog.objects.filter(event="review_saved_draft").latest("pk")
        self.assertEqual(entry.details["totals"], self.review.totals())

    def test_stale_draft_cannot_overwrite_a_newer_final(self):
        stale = build_review_form(self.review, data={"action": "draft", "notes": "old"})
        self.assertTrue(stale.is_valid())
        self.client.post(self.url, self._payload(action="final"))
        from django.core.exceptions import PermissionDenied

        with self.assertRaises(PermissionDenied):
            stale.save()
        self.review.refresh_from_db()
        self.assertTrue(self.review.is_final)
        self.assertEqual(self.review.totals()["total"], 100)

    def test_opening_or_invalid_submission_does_not_create_a_draft(self):
        assignment = assign(self.reviewer, make_paper("PT", kind="poster"))
        url = reverse("reviews:poster_detail", args=[assignment.pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertFalse(Review.objects.filter(assignment=assignment).exists())
        self.client.post(url, {"action": "final"})
        self.assertFalse(Review.objects.filter(assignment=assignment).exists())

    def test_new_poster_draft_then_final(self):
        assignment = assign(self.reviewer, make_paper("PT", kind="poster"))
        url = reverse("reviews:poster_detail", args=[assignment.pk])
        scores = {f"score_{c.pk}": "٥" for c in Criterion.objects.filter(form_kind="poster")}
        data = {**scores, "standing": "best_poster", "publishability": "B"}
        form = self.client.post(url, dict(data, action="draft"), follow=True).context["form"]
        self.assertEqual(form["standing"].value(), "best_poster")
        self.assertEqual(self.client.post(url, dict(data, action="final")).status_code, 302)
        self.assertEqual(assignment.review.totals()["total"], 40)
        self.assertEqual(self.client.get(reverse("reviews:print", args=[assignment.pk])).status_code, 200)

    def test_final_review_is_locked_for_reviewer(self):
        self.client.post(self.url, self._payload(action="final"))
        self.review.refresh_from_db()
        self.assertEqual(self.review.status, Review.Status.FINAL)

        response = self.client.post(self.url, self._payload(action="draft"))
        self.assertEqual(response.status_code, 403)

        # Read-only view still renders.
        self.assertEqual(self.client.get(self.url).status_code, 200)

    def test_incomplete_review_cannot_be_finalized(self):
        response = self.client.post(
            self.url,
            {"action": "final", "publishability": "A", "standing": "best_speaker"},
        )
        self.assertEqual(response.status_code, 200)
        self.review.refresh_from_db()
        self.assertEqual(self.review.status, Review.Status.DRAFT)
        self.assertContains(response, "برای ثبت نهایی")


class CriterionDeletionSafetyTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.admin = make_staff_admin(
            "crit-admin", User.Roles.REVIEWER_ADMIN, "reviewer_admins"
        )
        cls.criterion = Criterion.objects.filter(form_kind="oral").first()
        reviewer = make_reviewer("crit-rev")
        paper = make_paper("CRIT-1")
        review = Review.objects.create(assignment=assign(reviewer, paper))
        # A draft score is enough to make the criterion undeletable
        # (Score.criterion is PROTECT).
        Score.objects.create(review=review, criterion=cls.criterion, value=1)

    def test_criterion_with_any_score_cannot_be_deleted(self):
        self.client.force_login(self.admin)
        response = self.client.get(
            reverse(
                "reviewer_admin:reviews_criterion_delete",
                args=[self.criterion.pk],
            )
        )
        self.assertEqual(response.status_code, 403)
        self.assertTrue(Criterion.objects.filter(pk=self.criterion.pk).exists())


class BranchScopedReviewerTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.admin = make_staff_admin("branch-admin", User.Roles.REVIEWER_ADMIN, "reviewer_admins")
        cls.laser_rev = make_reviewer("laser-rev")
        cls.laser_rev.review_field = "لیزر"
        cls.laser_rev.save(update_fields=["review_field"])
        cls.laser_paper = make_paper("LAS-1", kind="oral", field="لیزر")
        cls.quantum_paper = make_paper("QUA-1", kind="oral", field="کوانتومی")

    def test_reviewer_only_sees_and_reviews_papers_in_their_branch(self):
        self.client.force_login(self.laser_rev)
        oral_list = self.client.get("/reviewer/oral/")
        self.assertContains(oral_list, "LAS-1")
        self.assertNotContains(oral_list, "QUA-1")

        # Even if an assignment for another branch exists, reviewer cannot open or submit it.
        wrong_assignment = Assignment.objects.create(reviewer=self.laser_rev, paper=self.quantum_paper)
        self.assertEqual(self.client.get(f"/reviewer/oral/{wrong_assignment.pk}/").status_code, 404)
        self.assertEqual(self.client.post(f"/reviewer/oral/{wrong_assignment.pk}/", {"action": "draft"}).status_code, 404)

        # Assignment.clean rejects mismatched branch.
        with self.assertRaises(ValidationError):
            Assignment(reviewer=self.laser_rev, paper=self.quantum_paper).full_clean()

        # Reviewer can open and save a draft for their own branch paper.
        right_assignment = Assignment.objects.get(reviewer=self.laser_rev, paper=self.laser_paper)
        self.assertEqual(self.client.get(f"/reviewer/oral/{right_assignment.pk}/").status_code, 200)

    def test_admin_adding_paper_makes_it_visible_to_matching_branch_reviewer(self):
        self.client.force_login(self.admin)
        resp = self.client.post(
            "/reviewer/admin/reviews/paper/add/",
            {
                "code": "LAS-2",
                "title": "مقاله جدید لیزر",
                "presenter_name": "ارائه‌دهنده",
                "corresponding_author": "نویسنده",
                "field": "لیزر",
                "kind": "oral",
                "session_hall": "",
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.client.force_login(self.laser_rev)
        self.assertContains(self.client.get("/reviewer/oral/"), "LAS-2")
