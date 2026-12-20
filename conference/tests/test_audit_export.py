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


from tests.helpers import without_interactive_challenge

@without_interactive_challenge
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
            "/professor/login/",
            {"username": self.reviewer.username, "password": PASSWORD},
        )
        success = AuditLog.objects.filter(event="login_success").latest("created_at")
        self.assertEqual(success.area, "professor")
        self.assertEqual(success.user_id, self.reviewer.pk)

        self.client.post(
            "/student/login/",
            {"username": "nobody", "password": "nope"},
        )
        failure = AuditLog.objects.filter(event="login_failed").latest("created_at")
        self.assertEqual(failure.area, "student")
        self.assertEqual(failure.username_attempted, "nobody")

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

    def test_export_text_is_not_interpreted_as_formulas(self):
        values = ["=1+1", " +12", "@name", "-label", 0, -2, "متن"]
        headers = list("abcdefg")
        csv_data = csv_response("data.csv", headers, [values]).content.decode("utf-8-sig")
        row = list(csv.reader(StringIO(csv_data)))[1]
        self.assertEqual(row, ["'=1+1", "' +12", "'@name", "'-label", "0", "-2", "متن"])
        book = load_workbook(BytesIO(xlsx_response("data.xlsx", headers, [values]).content))
        self.assertEqual(book.active["A2"].data_type, "s")
        self.assertEqual([cell.value for cell in book.active[2]], values)

class RoleScopedUserPdfCsvExportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.superadmin = User.objects.create_superuser(
            username="root-exp", password="StrongPass!123", email="root@example.com"
        )
        cls.student_admin = make_staff_admin("s_admin_exp", User.Roles.STUDENT_ADMIN, "student_admins")
        cls.reviewer_admin = make_staff_admin("r_admin_exp", User.Roles.REVIEWER_ADMIN, "reviewer_admins")
        cls.creator_admin = make_staff_admin("c_admin_exp", User.Roles.CREATOR_ADMIN, "creator_admins")
        cls.student = User.objects.create_user(
            username="stu-exp",
            first_name="سارا",
            last_name="احمدی",
            email="sara@example.com",
            phone="09121112233",
            institution="دانشگاه شهید بهشتی",
            role=User.Roles.STUDENT,
        )
        cls.reviewer = User.objects.create_user(
            username="rev-exp",
            first_name="علی",
            last_name="کریمی",
            email="ali@example.com",
            phone="09123334455",
            institution="دانشگاه تهران",
            role=User.Roles.REVIEWER,
        )

    def test_superadmin_exports_all_users_with_full_fields_as_csv_and_pdf(self):
        self.client.force_login(self.superadmin)
        ids = [str(u.pk) for u in User.objects.all()]

        csv_resp = self.client.post(
            "/student/admin/accounts/user/",
            {"action": "export_csv", "_selected_action": ids},
        )
        self.assertEqual(csv_resp.status_code, 200)
        csv_text = csv_resp.content.decode("utf-8-sig")
        for expected in ("stu-exp", "rev-exp", "09121112233", "09123334455", "دانشگاه شهید بهشتی", "دانشگاه تهران"):
            self.assertIn(expected, csv_text)

        pdf_resp = self.client.post(
            "/student/admin/accounts/user/",
            {"action": "export_pdf", "_selected_action": ids},
        )
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertEqual(pdf_resp["Content-Type"], "application/pdf")
        self.assertTrue(pdf_resp.content.startswith(b"%PDF-"))
        self.assertEqual(AuditLog.objects.filter(event="export").latest("created_at").details["format"], "pdf")

    def test_section_admins_only_view_and_export_their_own_section(self):
        # Student admin sees and exports only students in UserAdmin, not reviewers.
        self.client.force_login(self.student_admin)
        ids = [str(self.student.pk), str(self.reviewer.pk)]
        resp_s = self.client.post(
            "/student/admin/accounts/user/",
            {"action": "export_csv", "_selected_action": ids},
        )
        self.assertEqual(resp_s.status_code, 200)
        text_s = resp_s.content.decode("utf-8-sig")
        self.assertIn("stu-exp", text_s)
        self.assertNotIn("rev-exp", text_s)

        # Student admin can export participants directory as PDF/CSV, reviewer_admin cannot.
        dir_pdf = self.client.get("/student/admin/participants/", {"export": "pdf"})
        self.assertEqual(dir_pdf.status_code, 200)
        self.assertTrue(dir_pdf.content.startswith(b"%PDF-"))

        # The review desk no longer provides per-reviewer account exports.
        self.client.force_login(self.reviewer_admin)
        self.assertEqual(self.client.get('/reviewer/admin/accounts/user/').status_code, 404)
        self.assertNotEqual(self.client.get('/student/admin/participants/', {'export': 'csv'}).status_code, 200)

        # Creator admin cannot view or export users.
        self.client.force_login(self.creator_admin)
        self.assertEqual(self.client.get("/creator/admin/accounts/user/").status_code, 403)
        self.assertNotEqual(self.client.get("/student/admin/accounts/user/").status_code, 200)
