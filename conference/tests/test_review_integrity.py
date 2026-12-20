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
        cls.review = Review.objects.create(assignment=cls.assignment)
        cls.criterion = Criterion.objects.get(form_kind="oral", order=1)
        Score.objects.create(review=cls.review, criterion=cls.criterion, value=8)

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
