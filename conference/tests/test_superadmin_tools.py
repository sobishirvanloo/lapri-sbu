from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.management import call_command
from django.test import TestCase, override_settings

from accounts.models import User
from content.models import ProgramBlock, YaldaEntry, YaldaSection
from tests.helpers import make_staff_admin, make_user, seed
from tests.test_yalda_cms import picture


class SuperadminToolsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.superadmin = User.objects.create_superuser("sup-root", "root@example.com", "StrongPass!123")
        cls.student_admin = make_staff_admin("sup-stu-adm", User.Roles.STUDENT_ADMIN, "student_admins")
        cls.creator_admin = make_staff_admin("sup-cre-adm", User.Roles.CREATOR_ADMIN, "creator_admins")
        cls.student = make_user("sup-stu", User.Roles.STUDENT, first_name="نگار", email="negar@example.com")

    def test_server_status_page_is_superadmin_only(self):
        self.client.force_login(self.superadmin)
        resp = self.client.get("/student/admin/server-status/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "حافظهٔ رم")
        self.assertContains(resp, "فضای دیسک")

        for actor in (self.student_admin, self.creator_admin, self.student):
            self.client.force_login(actor)
            self.assertNotEqual(self.client.get("/student/admin/server-status/").status_code, 200)

    def test_superadmin_can_adjust_yalda_photo_votes_up_and_down(self):
        with TemporaryDirectory() as tmp, override_settings(MEDIA_ROOT=tmp):
            ProgramBlock.objects.filter(slot="yalda").update(is_published=True)
            section = YaldaSection.objects.get(key="golden")
            section.is_published = True
            section.save()
            entry = YaldaEntry.objects.create(
                section=section,
                user=self.student,
                title="نور لیزر",
                image=picture(),
                moderation_status=YaldaEntry.Moderation.APPROVED,
                is_visible=True,
            )

            # Creator admin cannot see vote_adjustment or run vote actions
            self.client.force_login(self.creator_admin)
            cre_change = self.client.get(f"/creator/admin/content/yaldaentry/{entry.pk}/change/")
            self.assertEqual(cre_change.status_code, 200)
            self.assertNotContains(cre_change, 'name="vote_adjustment"')

            # Superadmin increases and decreases votes
            self.client.force_login(self.superadmin)
            self.client.post(
                "/creator/admin/content/yaldaentry/",
                {"action": "increase_votes", "_selected_action": [str(entry.pk)]},
            )
            self.client.post(
                "/creator/admin/content/yaldaentry/",
                {"action": "increase_votes", "_selected_action": [str(entry.pk)]},
            )
            entry.refresh_from_db()
            self.assertEqual(entry.vote_adjustment, 2)

            gallery = self.client.get("/quantum-yalda/golden/gallery/")
            self.assertContains(gallery, "2")

            self.client.post(
                "/creator/admin/content/yaldaentry/",
                {"action": "decrease_votes", "_selected_action": [str(entry.pk)]},
            )
            entry.refresh_from_db()
            self.assertEqual(entry.vote_adjustment, 1)

    def test_server_csv_export_command_writes_private_csv_without_passwords(self):
        with TemporaryDirectory() as tmp:
            out_file = Path(tmp) / "users.csv"
            call_command("export_users_server_csv", output=str(out_file))
            self.assertTrue(out_file.exists())
            content = out_file.read_text(encoding="utf-8-sig")
            self.assertIn("sup-stu", content)
            self.assertIn("negar@example.com", content)
            self.assertNotIn("StrongPass!123", content)
            self.assertNotIn("argon2", content)
