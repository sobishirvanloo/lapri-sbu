import io
import zipfile
from tempfile import TemporaryDirectory

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from openpyxl import Workbook

from accounts.models import User
from reviews.models import Assignment, Paper, ReviewSection
from tests.helpers import make_reviewer, make_staff_admin, seed


def _pdf_bytes(tag=b"paper"):
    return b"%PDF-1.4\n%" + tag + b"\n%%EOF"


def _docx_bytes():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types></Types>")
        zf.writestr("word/document.xml", "<document/>")
    return buf.getvalue()


def _zip_upload(entries, name="papers.zip"):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for arcname, payload in entries:
            zf.writestr(arcname, payload)
    return SimpleUploadedFile(name, buf.getvalue(), content_type="application/zip")


def _csv_upload(rows, name="meta.csv"):
    lines = [",".join(str(c) for c in row) for row in rows]
    data = ("\ufeff" + "\n".join(lines)).encode("utf-8")
    return SimpleUploadedFile(name, data, content_type="text/csv")


def _xlsx_upload(rows, name="meta.xlsx"):
    wb = Workbook()
    ws = wb.active
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return SimpleUploadedFile(
        name,
        buf.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


class BulkPaperUploadTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.admin = make_staff_admin("bulk-rev-admin", User.Roles.REVIEWER_ADMIN, "reviewer_admins")
        cls.rev_optics = make_reviewer("bulk-rev-optics")
        cls.rev_plasma = make_reviewer("bulk-rev-plasma")
        cls.rev_plasma.review_field = "پلاسما"
        cls.rev_plasma.save(update_fields=["review_field"])
        cls.student = User.objects.create_user("bulk-stu", role=User.Roles.STUDENT)

    def setUp(self):
        self.enterContext(override_settings(MEDIA_ROOT=self.enterContext(TemporaryDirectory())))

    def test_bulk_upload_csv_and_zip_maps_files_and_isolates_reviewer_access(self):
        self.client.force_login(self.admin)
        z = _zip_upload([
            ("1024.pdf", _pdf_bytes(b"1024")),
            ("1025.docx", _docx_bytes()),
        ])
        m = _csv_upload([
            ["ردیف", "شماره مقاله", "عنوان مقاله", "نویسندگان"],
            ["1", "1024", "مقاله لیزر اول", "دکتر الف، دکتر ب"],
            ["2", "1025", "مقاله لیزر دوم", "دکتر ج"],
        ])
        resp = self.client.post(
            "/reviewer/admin/reviews/paper/bulk-upload/",
            {
                "category": "اپتیک",
                "kind": "oral",
                "reviewer": self.rev_optics.pk,
                "zip_file": z,
                "metadata_file": m,
            },
        )
        self.assertEqual(resp.status_code, 302)
        p1 = Paper.objects.get(code="1024")
        p2 = Paper.objects.get(code="1025")
        self.assertEqual(p1.field, "اپتیک")
        self.assertEqual(p1.corresponding_author, "دکتر الف، دکتر ب")
        self.assertEqual(p1.document_name, "1024.pdf")
        self.assertEqual(p2.document_name, "1025.docx")

        # Public /media/papers/... must not expose paper documents.
        self.assertEqual(self.client.get(f"/media/{p1.document.name}").status_code, 404)

        # Reviewer gets assigned to category and sees + downloads own papers only.
        self.rev_optics.refresh_from_db()
        self.assertEqual(self.rev_optics.review_field, "اپتیک")
        a1 = Assignment.objects.get(reviewer=self.rev_optics, paper=p1)
        # Imported sections start closed; the administrator opens this batch.
        ReviewSection.objects.filter(category="اپتیک", kind="oral").update(is_open=True)

        self.client.force_login(self.rev_optics)
        oral = self.client.get("/reviewer/oral/")
        self.assertContains(oral, "۱۰۲۴")
        self.assertContains(oral, "مقاله لیزر اول")
        self.assertContains(oral, "دکتر الف، دکتر ب")
        dl = self.client.get(f"/reviewer/paper/{a1.pk}/download/")
        self.assertEqual(dl.status_code, 200)
        self.assertEqual(dl["X-Content-Type-Options"], "nosniff")
        self.assertEqual(b"".join(dl.streaming_content), _pdf_bytes(b"1024"))

        # Another category's reviewer cannot access or download.
        self.client.force_login(self.rev_plasma)
        self.assertNotContains(self.client.get("/reviewer/oral/"), "1024")
        self.assertEqual(self.client.get(f"/reviewer/paper/{a1.pk}/download/").status_code, 404)

    def test_bulk_upload_xlsx_succeeds(self):
        self.client.force_login(self.admin)
        z = _zip_upload([("2001.pdf", _pdf_bytes(b"2001"))])
        m = _xlsx_upload([
            ["ردیف", "شماره مقاله", "عنوان مقاله", "نویسندگان"],
            [1, "2001", "مقاله اکسل", "نویسنده نمونه"],
        ])
        resp = self.client.post(
            "/reviewer/admin/reviews/paper/bulk-upload/",
            {"category": "پلاسما", "kind": "poster", "zip_file": z, "metadata_file": m},
        )
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(Paper.objects.filter(code="2001", field="پلاسما", kind="poster").exists())

    def test_rejects_zip_slip_disallowed_extensions_spoofed_magic_and_mismatches(self):
        self.client.force_login(self.admin)
        meta_ok = _csv_upload([
            ["ردیف", "شماره مقاله", "عنوان مقاله", "نویسندگان"],
            ["1", "3001", "مقاله تست", "نویسنده"],
        ])
        cases = [
            ("zip_slip", _zip_upload([("../../3001.pdf", _pdf_bytes())]), meta_ok),
            ("exe_file", _zip_upload([("3001.exe", b"MZ...")]), meta_ok),
            ("spoofed_pdf", _zip_upload([("3001.pdf", b"<script>alert(1)</script>")]), meta_ok),
            (
                "missing_in_zip",
                _zip_upload([("3001.pdf", _pdf_bytes())]),
                _csv_upload([
                    ["ردیف", "شماره مقاله", "عنوان مقاله", "نویسندگان"],
                    ["1", "3001", "الف", "ب"],
                    ["2", "3002", "ج", "د"],
                ]),
            ),
            (
                "extra_in_zip",
                _zip_upload([("3001.pdf", _pdf_bytes()), ("9999.pdf", _pdf_bytes())]),
                meta_ok,
            ),
        ]
        for label, z_file, m_file in cases:
            with self.subTest(case=label):
                m_file.seek(0)
                resp = self.client.post(
                    "/reviewer/admin/reviews/paper/bulk-upload/",
                    {"category": "اپتیک", "kind": "oral", "zip_file": z_file, "metadata_file": m_file},
                )
                self.assertEqual(resp.status_code, 200)
                self.assertTrue(resp.context["upload_errors"])
                self.assertFalse(Paper.objects.filter(code="3001").exists())

    def test_non_admin_cannot_access_bulk_upload(self):
        for actor in (self.rev_optics, self.student):
            self.client.force_login(actor)
            self.assertNotEqual(self.client.get("/reviewer/admin/reviews/paper/bulk-upload/").status_code, 200)
