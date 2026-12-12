"""Tests 4 and 5: score validation, server-side totals, finalization lock."""
from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from reviews.models import Criterion, Review, Score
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
