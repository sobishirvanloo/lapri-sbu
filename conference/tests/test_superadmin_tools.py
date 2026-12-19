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

            # Creator admin cannot see vote_adjustment, vote_count input, or run vote actions
            self.client.force_login(self.creator_admin)
            cre_list = self.client.get("/creator/admin/content/yaldaentry/")
            self.assertEqual(cre_list.status_code, 200)
            self.assertNotContains(cre_list, 'name="vote_count"')
            self.assertNotContains(cre_list, 'value="increase_votes"')
            cre_change = self.client.get(f"/creator/admin/content/yaldaentry/{entry.pk}/change/")
            self.assertEqual(cre_change.status_code, 200)
            self.assertNotContains(cre_change, 'name="vote_adjustment"')

            # Superadmin sees vote_count input and adjusts votes by arbitrary amount (including Persian digits)
            self.client.force_login(self.superadmin)
            sup_list = self.client.get("/creator/admin/content/yaldaentry/")
            self.assertEqual(sup_list.status_code, 200)
            self.assertContains(sup_list, 'name="vote_count"')

            self.client.post(
                "/creator/admin/content/yaldaentry/",
                {"action": "increase_votes", "vote_count": "12", "_selected_action": [str(entry.pk)]},
            )
            self.client.post(
                "/creator/admin/content/yaldaentry/",
                {"action": "increase_votes", "vote_count": "۳", "_selected_action": [str(entry.pk)]},
            )
            entry.refresh_from_db()
            self.assertEqual(entry.vote_adjustment, 15)

            # Invalid vote_count leaves vote_adjustment unchanged
            for bad_val in ("0", "-5", "abc", "1000001"):
                self.client.post(
                    "/creator/admin/content/yaldaentry/",
                    {"action": "increase_votes", "vote_count": bad_val, "_selected_action": [str(entry.pk)]},
                )
            entry.refresh_from_db()
            self.assertEqual(entry.vote_adjustment, 15)

            gallery = self.client.get("/quantum-yalda/golden/gallery/")
            self.assertContains(gallery, "15")

            self.client.post(
                "/creator/admin/content/yaldaentry/",
                {"action": "decrease_votes", "vote_count": "4", "_selected_action": [str(entry.pk)]},
            )
            entry.refresh_from_db()
            self.assertEqual(entry.vote_adjustment, 11)

            # Default blank vote_count falls back to 1
            self.client.post(
                "/creator/admin/content/yaldaentry/",
                {"action": "decrease_votes", "_selected_action": [str(entry.pk)]},
            )
            entry.refresh_from_db()
            self.assertEqual(entry.vote_adjustment, 10)

    def test_photo_uploader_cannot_see_voter_identities(self):
        from content.yalda_models import YaldaVote

        with TemporaryDirectory() as tmp, override_settings(MEDIA_ROOT=tmp):
            ProgramBlock.objects.filter(slot="yalda").update(is_published=True)
            section = YaldaSection.objects.get(key="golden")
            section.is_published = True
            section.save()
            voter = make_user(
                "secret_voter_99",
                User.Roles.STUDENT,
                first_name="ناشناس‌رأی",
                last_name="مخفی",
                email="secret-voter@example.com",
                phone="09129998877",
            )
            entry = YaldaEntry.objects.create(
                section=section,
                user=self.student,
                title="عکس من",
                image=picture(),
                moderation_status=YaldaEntry.Moderation.APPROVED,
                is_visible=True,
            )
            YaldaVote.objects.create(user=voter, section=section, entry=entry, slot=1)

            self.client.force_login(self.student)
            for page_url in (
                "/quantum-yalda/",
                "/quantum-yalda/golden/gallery/",
                f"/quantum-yalda/golden/gallery/{entry.pk}/",
                "/profile/",
            ):
                resp = self.client.get(page_url)
                self.assertEqual(resp.status_code, 200)
                for secret in ("secret_voter_99", "ناشناس‌رأی", "secret-voter@example.com", "09129998877"):
                    self.assertNotContains(resp, secret)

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
