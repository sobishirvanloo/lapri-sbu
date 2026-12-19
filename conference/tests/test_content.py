"""Creator-admin panel and editable public content."""
import tempfile

from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from content.models import Page, SiteFile, SiteSettings, Topic
from tests.helpers import PASSWORD, make_reviewer, make_staff_admin, seed


from tests.helpers import without_interactive_challenge

@without_interactive_challenge
class CreatorPanelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.creator = make_staff_admin(
            "content-admin", User.Roles.CREATOR_ADMIN, "creator_admins"
        )
        cls.superadmin = User.objects.create_superuser(
            username="content-root", password=PASSWORD, email="root@example.com"
        )
        cls.reviewer = make_reviewer("content-rev")

    def test_creator_admin_logs_into_its_own_panel(self):
        response = self.client.post(
            "/creator/login/",
            {"username": self.creator.username, "password": PASSWORD},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], "/creator/")
        self.assertEqual(self.client.get("/creator/").status_code, 200)
        self.assertEqual(self.client.get("/creator/admin/").status_code, 200)

    def test_creator_admin_is_isolated_from_other_areas(self):
        self.client.force_login(self.creator)
        for url in (
            "/reviewer/",
            "/student/",
            "/reviewer/admin/",
            "/student/admin/",
        ):
            with self.subTest(url=url):
                self.assertNotEqual(self.client.get(url).status_code, 200)

    def test_creator_admin_cannot_manage_users(self):
        self.client.force_login(self.creator)
        response = self.client.get("/creator/admin/accounts/user/")
        self.assertEqual(response.status_code, 403)

    def test_superadmin_can_create_creator_admin_here(self):
        self.client.force_login(self.superadmin)
        response = self.client.post(
            "/creator/admin/accounts/user/add/",
            {
                "username": "new-content-admin",
                "password1": PASSWORD,
                "password2": PASSWORD,
                "first_name": "",
                "last_name": "",
                "email": "content@example.com",
                "is_active": "on",
                "role": User.Roles.CREATOR_ADMIN,
                "_save": "ذخیره",
            },
        )
        self.assertEqual(response.status_code, 302)
        user = User.objects.get(username="new-content-admin")
        self.assertEqual(user.role, User.Roles.CREATOR_ADMIN)
        self.assertTrue(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertTrue(user.groups.filter(name="creator_admins").exists())

    def test_superadmin_can_enter_creator_panel(self):
        self.client.force_login(self.superadmin)
        self.assertEqual(self.client.get("/creator/").status_code, 200)
        self.assertEqual(self.client.get("/creator/admin/").status_code, 200)


class PublicContentTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()

    def test_home_renders_editable_settings_and_topics(self):
        settings_obj = SiteSettings.load()
        settings_obj.hero_title = "عنوان آزمایشی کنفرانس"
        settings_obj.save()
        Topic.objects.create(title="محور آزمایشی", description="توضیح")

        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "عنوان آزمایشی کنفرانس")
        self.assertContains(response, "محور آزمایشی")

    def test_contact_details_and_page_specific_metadata_are_rendered(self):
        settings = SiteSettings.load()
        settings.contact_phone = "12345678"
        settings.contact_email = "office@example.com"
        settings.meta_description = "general description"
        settings.save()
        Page.objects.create(slug="custom", title="صفحه", meta_description="page description")
        home = self.client.get("/")
        self.assertContains(home, "mailto:office@example.com")
        self.assertContains(home, "tel:12345678")
        self.assertContains(home, 'content="general description"')
        self.assertContains(self.client.get("/p/custom/"), 'content="page description"')

    def test_published_page_is_public_unpublished_is_404(self):
        Page.objects.create(slug="about-test", title="صفحه آزمایشی", body="<p>متن</p>")
        response = self.client.get("/p/about-test/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "صفحه آزمایشی")

        Page.objects.create(slug="درباره-ما", title="درباره ما")
        self.assertEqual(self.client.get("/p/درباره-ما/").status_code, 200)

        Page.objects.create(
            slug="draft-test", title="پیش‌نویس", is_published=False
        )
        self.assertEqual(self.client.get("/p/draft-test/").status_code, 404)

    def test_creator_area_requires_login(self):
        response = self.client.get("/creator/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/creator/login/", response["Location"])

    def test_only_public_site_files_are_served(self):
        with tempfile.TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                public = SiteFile.objects.create(
                    title="عمومی",
                    file=ContentFile(b"public-data", name="site-files/public.txt"),
                )
                private = SiteFile.objects.create(
                    title="خصوصی",
                    file=ContentFile(b"private-data", name="site-files/private.txt"),
                    is_public=False,
                )
                self.assertEqual(
                    self.client.get(public.file.url).status_code, 200
                )
                self.assertEqual(
                    self.client.get(private.file.url).status_code, 404
                )

    def test_creator_admin_can_download_private_file_through_admin(self):
        with tempfile.TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                private = SiteFile.objects.create(
                    title="خصوصی",
                    file=ContentFile(b"private-data", name="site-files/admin.txt"),
                    is_public=False,
                )
                creator = make_staff_admin(
                    "file-admin", User.Roles.CREATOR_ADMIN, "creator_admins"
                )
                self.client.force_login(creator)
                response = self.client.get(
                    reverse(
                        "creator_admin:content_sitefile_download",
                        args=[private.pk],
                    )
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(
                    b"".join(response.streaming_content), b"private-data"
                )
                self.assertEqual(self.client.get(private.file.url).status_code, 404)
