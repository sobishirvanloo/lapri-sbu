"""Regression cases for changing a rubric or an assignment after grading."""
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from reviews.forms import build_review_form
from reviews.models import Assignment, Criterion, Review, Score
from tests.helpers import assign, make_paper, make_reviewer, seed


class ReviewIntegrityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.user = make_reviewer()
        cls.paper = make_paper()
        cls.assignment = assign(cls.user, cls.paper)
        cls.url = reverse("reviews:oral_detail", args=[cls.assignment.pk])
        cls.review = Review.objects.create(assignment=cls.assignment)
        cls.criterion = Criterion.objects.get(form_kind="oral", order=1)
        Score.objects.create(review=cls.review, criterion=cls.criterion, value=8)

    def test_disabled_scores_do_not_leak_into_draft_or_later_final(self):
        self.criterion.is_active = False
        self.criterion.save()
        self.assertEqual(self.review.totals()["total"], 0)
        self.client.force_login(self.user)
        data = {f"score_{c.pk}": "1" for c in Criterion.objects.filter(form_kind="oral", is_active=True)}
        data.update(action="final", standing="honorable", publishability="A", strengths="a", weaknesses="b")
        self.assertEqual(self.client.post(self.url, data).status_code, 302)
        self.review.refresh_from_db()
        self.assertEqual(self.review.totals()["total"], 13)

    def test_final_and_print_keep_the_scored_criteria_after_deactivation(self):
        self.review.status = Review.Status.FINAL
        self.review.save()
        self.criterion.is_active = False
        self.criterion.save()
        self.client.force_login(self.user)
        for url in (self.url, reverse("reviews:print", args=[self.assignment.pk])):
            response = self.client.get(url)
            self.assertContains(response, self.criterion.text)
            self.assertEqual(response.context["limits"]["total"], self.criterion.max_score)
            self.assertEqual(response.context["totals"]["total"], 8)

    def test_cannot_finalize_without_any_active_criteria(self):
        Criterion.objects.filter(form_kind="oral").update(is_active=False)
        self.client.force_login(self.user)
        self.client.post(self.url, {"action": "final", "publishability": "A", "standing": "honorable",
                                   "strengths": "a", "weaknesses": "b"})
        self.review.refresh_from_db()
        self.assertFalse(self.review.is_final)

    def test_paper_cannot_switch_form_after_a_review(self):
        self.paper.kind = "poster"
        with self.assertRaises(ValidationError):
            self.paper.full_clean()

    def test_existing_review_cannot_be_transferred_to_another_paper(self):
        self.assignment.paper = make_paper("OTHER")
        with self.assertRaises(ValidationError):
            self.assignment.full_clean()

    def test_reassigned_before_first_save_rejects_stale_form(self):
        assignment = assign(self.user, make_paper("NEW"))
        form = build_review_form(Review(assignment=assignment), data={"action": "draft", "notes": "old"})
        self.assertTrue(form.is_valid())
        Assignment.objects.filter(pk=assignment.pk).update(reviewer=make_reviewer("replacement"))
        with self.assertRaises(PermissionDenied):
            form.save()
        self.assertFalse(Review.objects.filter(assignment=assignment).exists())

    def test_removed_criterion_during_save_does_not_erase_existing_draft(self):
        data = {"action": "draft", f"score_{self.criterion.pk}": "3"}
        form = build_review_form(self.review, data=data)
        self.assertTrue(form.is_valid())
        Criterion.objects.filter(pk=self.criterion.pk).update(is_active=False)
        with self.assertRaises(ValidationError):
            form.save()
        self.assertEqual(self.review.scores.get().value, 8)

    def test_criterion_cannot_change_groups_after_grading(self):
        self.criterion.group = "publishability"
        with self.assertRaises(ValidationError):
            self.criterion.full_clean()

    def test_incompatible_criterion_groups_are_rejected(self):
        with self.assertRaises(ValidationError):
            Criterion(form_kind="poster", group="speaker", text="extra", max_score=2, order=9).full_clean()

    def test_admin_cannot_delete_final_results_through_parents(self):
        self.review.status = Review.Status.FINAL
        self.review.save()
        self.client.force_login(User.objects.create_superuser(username="test-admin"))
        for obj in (self.assignment, self.paper):
            with self.subTest(model=obj._meta.model_name):
                url = reverse(f"reviewer_admin:reviews_{obj._meta.model_name}_delete", args=[obj.pk])
                self.assertEqual(self.client.get(url).status_code, 403)
