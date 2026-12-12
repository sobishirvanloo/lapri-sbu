"""Test 7 and 8: audit rows for key events, and exact export contents."""
import csv
from io import BytesIO, StringIO

from django.test import TestCase
from openpyxl import load_workbook

from accounts.models import User
from audit.exports import csv_response, xlsx_response
from audit.models import AuditLog
from reviews.models import Assignment, Criterion, Review, Score
from tests.helpers import (
    PASSWORD,
    assign,
    make_paper,
    make_reviewer,
    make_staff_admin,
    seed,
)


class AuditLoggingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.reviewer = make_reviewer()
        cls.paper = make_paper()
        cls.assignment = assign(cls.reviewer, cls.paper)
        cls.reviewer_admin = make_staff_admin(
            "r_admin", User.Roles.REVIEWER_ADMIN, "reviewer_admins"
        )

    def test_login_success_and_failure_are_logged(self):
        self.client.post(
            "/reviewer/login/",
            {"username": self.reviewer.username, "password": PASSWORD},
        )
        success = AuditLog.objects.filter(event="login_success").latest("created_at")
        self.assertEqual(success.area, "reviewer")
        self.assertEqual(success.user_id, self.reviewer.pk)

        self.client.post(
            "/student/login/",
            {"username": "nobody", "password": "nope"},
        )
        failure = AuditLog.objects.filter(event="login_failed").latest("created_at")
        self.assertEqual(failure.area, "student")
        self.assertEqual(failure.username_attempted, "nobody")

    def test_review_finalization_is_logged(self):
        self.client.force_login(self.reviewer)
        criteria = Criterion.objects.filter(form_kind="oral", is_active=True)
        payload = {"action": "final", "publishability": "A", "standing": "best_speaker",
                   "strengths": "قوت", "weaknesses": "ضعف", "notes": ""}
        for criterion in criteria:
            payload[f"score_{criterion.pk}"] = str(criterion.max_score)

        self.client.post(f"/reviewer/oral/{self.assignment.pk}/", payload)
        entry = AuditLog.objects.filter(event="review_finalized").latest("created_at")
        self.assertEqual(entry.area, "reviewer")
        self.assertEqual(entry.user_id, self.reviewer.pk)
        self.assertEqual(entry.details["paper_code"], self.paper.code)

    def test_admin_add_is_logged(self):
        self.client.force_login(self.reviewer_admin)
        response = self.client.post(
            "/reviewer/admin/reviews/paper/add/",
            {
                "code": "ADM-1",
                "title": "مقاله از پنل",
                "presenter_name": "ارائه‌دهنده",
                "corresponding_author": "نویسنده",
                "field": "اپتیک",
                "kind": "oral",
                "session_hall": "",
                "_save": "ذخیره",
            },
        )
        self.assertEqual(response.status_code, 302)
        entry = AuditLog.objects.filter(event="admin_add").latest("created_at")
        self.assertEqual(entry.area, "reviewer")
        self.assertIn("ADM-1", entry.object_repr)


class ExportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.reviewer_admin = make_staff_admin(
            "r_admin2", User.Roles.REVIEWER_ADMIN, "reviewer_admins"
        )
        cls.oral = make_paper("OR-1", kind="oral", field="اپتیک")
        cls.oral2 = make_paper("OR-2", kind="oral", field="اپتیک")
        cls.poster = make_paper("PO-1", kind="poster", field="اپتیک")

    def test_csv_export_contains_exactly_the_filtered_rows(self):
        self.client.force_login(self.reviewer_admin)
        ids = [str(p.pk) for p in (self.oral, self.oral2, self.poster)]
        response = self.client.post(
            "/reviewer/admin/reviews/paper/?kind=oral",
            {"action": "export_csv", "_selected_action": ids},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/csv", response["Content-Type"])
        text = response.content.decode("utf-8-sig")
        lines = [line for line in StringIO(text).read().splitlines() if line]
        self.assertEqual(len(lines), 3)  # header + 2 oral papers
        self.assertIn("OR-1", text)
        self.assertIn("OR-2", text)
        self.assertNotIn("PO-1", text)

        entry = AuditLog.objects.filter(event="export").latest("created_at")
        self.assertEqual(entry.details["format"], "csv")

    def test_csv_exports_display_labels_not_bound_methods(self):
        self.client.force_login(self.reviewer_admin)
        response = self.client.post(
            "/reviewer/admin/reviews/paper/",
            {"action": "export_csv", "_selected_action": [self.oral.pk]},
        )
        rows = list(csv.reader(StringIO(response.content.decode("utf-8-sig"))))
        self.assertEqual(rows[1][2], self.oral.get_kind_display())

    def test_export_text_is_not_interpreted_as_formulas(self):
        values = ["=1+1", " +12", "@name", "-label", 0, -2, "متن"]
        headers = list("abcdefg")
        csv_data = csv_response("data.csv", headers, [values]).content.decode("utf-8-sig")
        row = list(csv.reader(StringIO(csv_data)))[1]
        self.assertEqual(row, ["'=1+1", "' +12", "'@name", "'-label", "0", "-2", "متن"])
        book = load_workbook(BytesIO(xlsx_response("data.xlsx", headers, [values]).content))
        self.assertEqual(book.active["A2"].data_type, "s")
        self.assertEqual([cell.value for cell in book.active[2]], values)

    def test_zero_is_a_real_score_and_unreviewed_papers_have_no_rank(self):
        assignment = Assignment.objects.create(reviewer=make_reviewer("zero"), paper=self.oral2)
        review = Review.objects.create(assignment=assignment, status=Review.Status.FINAL)
        for criterion in Criterion.objects.filter(form_kind="oral"):
            Score.objects.create(review=review, criterion=criterion, value=0)
        self.client.force_login(self.reviewer_admin)
        url = "/reviewer/admin/reviews/review/results/"
        response = self.client.get(url)
        self.assertEqual(response.context["data"]["rows"][0]["paper"], self.oral2)
        self.assertIn("۰.۰", response.content.decode())
        sheet = load_workbook(BytesIO(self.client.get(url, {"export": "xlsx"}).content)).active
        self.assertEqual(sheet["A2"].value, 1)
        self.assertIsNone(sheet["A3"].value)

    def test_xlsx_results_export_is_filtered(self):
        # One final review on the first oral paper only.
        assignment = Assignment.objects.create(reviewer=make_reviewer("rev-a"), paper=self.oral)
        review = Review.objects.create(
            assignment=assignment,
            status=Review.Status.FINAL,
            publishability="A",
            standing="best_speaker",
        )
        for criterion in Criterion.objects.filter(form_kind="oral", is_active=True):
            Score.objects.create(review=review, criterion=criterion, value=criterion.max_score)

        self.client.force_login(self.reviewer_admin)
        response = self.client.get(
            "/reviewer/admin/reviews/review/results/",
            {"kind": "oral", "field": "اپتیک", "export": "xlsx"},
        )
        self.assertEqual(response.status_code, 200)
        workbook = load_workbook(BytesIO(response.content))
        sheet = workbook.active
        codes = [row[1] for row in sheet.iter_rows(min_row=2, values_only=True)]
        self.assertEqual(len(codes), 2)  # two oral papers in this field
        self.assertIn("OR-1", codes)
        self.assertNotIn("PO-1", codes)

        # The paper with a final review is ranked first.
        self.assertEqual(codes[0], "OR-1")
