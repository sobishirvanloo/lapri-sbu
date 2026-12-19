from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from content.models import ReviewerBankEntry, ReviewerBankField, TextGroup
from tests.helpers import make_staff_admin, seed


class ReviewerBankTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.creator = make_staff_admin("bank-creator", User.Roles.CREATOR_ADMIN, "creator_admins")
        cls.reviewer_admin = make_staff_admin("bank-rev-admin", User.Roles.REVIEWER_ADMIN, "reviewer_admins")
        cls.student_admin = make_staff_admin("bank-stu-admin", User.Roles.STUDENT_ADMIN, "student_admins")
        cls.superadmin = User.objects.create_superuser("bank-root", "root@example.com", "StrongPass!123")

    def test_public_page_and_more_menu_link_work_without_login(self):
        home = self.client.get("/")
        self.assertEqual(home.status_code, 200)
        self.assertContains(home, reverse("content:reviewer_bank"))
        self.assertContains(home, "بانک اطلاعات داوران و اساتید")

        page = self.client.get("/reviewers-bank/")
        self.assertEqual(page.status_code, 200)
        for expected in (
            "نام و نام خانوادگی (فارسی / لاتین)",
            "مرتبه علمی",
            "مقطع و رشته تحصیلی",
            "زمینه‌های تخصصی و کلیدواژه‌ها",
            "محل کار / وابستگی سازمانی",
            "شماره تماس (همراه / ثابت)",
            "پست الکترونیک (ایمیل)",
            "۱. لیزر و منابع نوری",
            "۸. اپتوالکترونیک و انرژی",
        ):
            self.assertContains(page, expected)

    def test_anonymous_submission_saves_entry_and_custom_field(self):
        extra = ReviewerBankField.objects.create(
            label="کد اورکید (ORCID)",
            kind="text",
            order=95,
            required=True,
        )
        resp = self.client.post(
            "/reviewers-bank/",
            {
                "full_name": "دکتر سارا نادری",
                "academic_rank": "دانشیار",
                "education": "دکتری فوتونیک",
                "specialties": "پلاسمونیک، لیزر",
                "affiliation": "دانشگاه شهید بهشتی",
                "phone": "09120001122",
                "email": "s.naderi@example.ac.ir",
                "notes": "فعال",
                extra.key: "0000-0001-2345-6789",
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.assertIn("submitted=1", resp["Location"])
        entry = ReviewerBankEntry.objects.get()
        self.assertEqual(entry.full_name, "دکتر سارا نادری")
        self.assertEqual(entry.email, "s.naderi@example.ac.ir")
        self.assertEqual(entry.answers[extra.key]["value"], "0000-0001-2345-6789")

    def test_creator_admin_can_add_edit_delete_fields_and_copy(self):
        self.client.force_login(self.creator)
        self.assertEqual(self.client.get("/creator/admin/content/reviewerbankfield/").status_code, 200)

        # Add a custom field
        add_resp = self.client.post(
            "/creator/admin/content/reviewerbankfield/add/",
            {
                "kind": "text",
                "label": "لینک گوگل اسکالر",
                "placeholder": "https://scholar.google.com/...",
                "help_text": "",
                "choices": "",
                "order": 100,
                "enabled": "on",
            },
        )
        self.assertEqual(add_resp.status_code, 302)
        added = ReviewerBankField.objects.get(label="لینک گوگل اسکالر")
        self.assertContains(self.client.get("/reviewers-bank/"), "لینک گوگل اسکالر")

        # Delete custom field
        del_resp = self.client.post(
            f"/creator/admin/content/reviewerbankfield/{added.pk}/delete/",
            {"post": "yes"},
        )
        self.assertEqual(del_resp.status_code, 302)
        self.assertFalse(ReviewerBankField.objects.filter(pk=added.pk).exists())

        # Edit page copy via TextGroup
        group, _ = TextGroup.objects.get_or_create(area="reviewer_bank")
        self.client.post(
            f"/creator/admin/content/textgroup/{group.pk}/change/",
            {
                "copy_kicker": "انجمن",
                "copy_title": "عنوان جدید بانک داوران",
                "copy_subtitle": "زیرعنوان جدید",
                "copy_intro": "راهنمای جدید",
                "copy_submit": "ارسال فرم",
                "copy_success": "ثبت شد",
                "copy_closed": "بسته است",
                "copy_guide_title": "جدول راهنما",
                "copy_guide_col_main": "حوزه",
                "copy_guide_col_sub": "زیرشاخه",
                "copy_back": "بازگشت",
            },
        )
        self.assertContains(self.client.get("/reviewers-bank/"), "عنوان جدید بانک داوران")

    def test_reviewer_and_student_admins_and_superadmin_export_csv_and_pdf(self):
        entry = ReviewerBankEntry.objects.create(
            full_name="دکتر مریم رضایی",
            academic_rank="استادیار",
            education="دکتری اپتیک",
            specialties="طیف‌سنجی",
            affiliation="دانشگاه تهران",
            phone="09129998877",
            email="m.rezaei@example.ac.ir",
        )
        for prefix, actor in (
            ("/reviewer/admin", self.reviewer_admin),
            ("/student/admin", self.student_admin),
            ("/reviewer/admin", self.superadmin),
        ):
            self.client.force_login(actor)
            url = f"{prefix}/content/reviewerbankentry/"
            self.assertEqual(self.client.get(url).status_code, 200)

            csv_resp = self.client.post(url, {"action": "export_csv", "_selected_action": [str(entry.pk)]})
            self.assertEqual(csv_resp.status_code, 200)
            self.assertIn("دکتر مریم رضایی", csv_resp.content.decode("utf-8-sig"))

            pdf_resp = self.client.post(url, {"action": "export_pdf", "_selected_action": [str(entry.pk)]})
            self.assertEqual(pdf_resp.status_code, 200)
            self.assertEqual(pdf_resp["Content-Type"], "application/pdf")
            self.assertTrue(pdf_resp.content.startswith(b"%PDF-"))

        # Creator admin cannot view entries
        self.client.force_login(self.creator)
        self.assertNotEqual(self.client.get("/reviewer/admin/content/reviewerbankentry/").status_code, 200)
