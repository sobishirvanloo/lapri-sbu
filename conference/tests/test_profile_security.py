"""Security and functional verification tests for header auth bar, user profile, avatar upload, and live game scoring."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image

from accounts.models import User
from audit.models import AuditLog
from content.yalda_models import OptoMazeScore
from tests.helpers import make_user, seed


def _make_image(fmt="PNG", size=(200, 150), with_exif=False, ext=None):
    buf = BytesIO()
    img = Image.new("RGB", size, (16, 140, 200))
    save_kwargs = {}
    if with_exif and fmt == "JPEG":
        exif = Image.Exif()
        exif[270] = "secret-gps-exif-payload"
        save_kwargs["exif"] = exif
    img.save(buf, fmt, **save_kwargs)
    suffix = ext or fmt.lower()
    return SimpleUploadedFile(f"avatar.{suffix}", buf.getvalue(), content_type=f"image/{fmt.lower()}")


class HeaderProfileAvatarSecurityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.media_root = Path(tmp.name)
        self.enterContext(override_settings(MEDIA_ROOT=self.media_root))

    def test_header_shows_username_profile_and_post_logout(self):
        anon = self.client.get("/")
        self.assertNotContains(anon, "header-account")
        self.assertNotContains(anon, 'action="/logout/"')

        student = make_user("ali_optics", User.Roles.STUDENT, first_name="علی", last_name="رضایی")
        self.client.force_login(student)
        home = self.client.get("/")
        self.assertContains(home, "header-account")
        self.assertContains(home, "<bdi>ali_optics</bdi>")
        self.assertContains(home, 'href="/profile/"')
        self.assertContains(home, 'action="/logout/"')

        # Logout must be POST-only (GET returns 405).
        self.assertEqual(self.client.get("/logout/").status_code, 405)
        resp = self.client.post("/logout/")
        self.assertEqual(resp.status_code, 302)
        self.assertFalse(self.client.get("/").wsgi_request.user.is_authenticated)

    def test_profile_requires_auth_and_blocks_mass_assignment_and_xss(self):
        self.assertEqual(self.client.get("/profile/").status_code, 302)
        self.assertEqual(self.client.get("/profile/avatar/").status_code, 302)

        student = make_user("sara_laser", User.Roles.STUDENT, phone="09123456789")
        self.client.force_login(student)

        page = self.client.get("/profile/")
        self.assertContains(page, "portal.css")
        self.assertContains(page, "@sara_laser")

        xss_name = 'سارا<script>alert(1)</script>'
        resp = self.client.post(
            "/profile/",
            {
                "first_name": xss_name,
                "last_name": "احمدی",
                "institution": "دانشگاه شهید بهشتی",
                "email": "sara@example.org",
                "bio": 'پژوهشگر اپتیک <img src=x onerror=alert(1)>',
                # Attempted privilege escalation / mass assignment:
                "username": "hijacked_admin",
                "role": User.Roles.SUPERADMIN,
                "is_staff": "true",
                "is_superuser": "true",
                "is_active": "false",
                "phone": "09999999999",
            },
            follow=True,
        )
        self.assertEqual(resp.status_code, 200)
        student.refresh_from_db()
        self.assertEqual(student.username, "sara_laser")
        self.assertEqual(student.role, User.Roles.STUDENT)
        self.assertFalse(student.is_staff)
        self.assertFalse(student.is_superuser)
        self.assertTrue(student.is_active)
        self.assertEqual(student.phone, "09123456789")
        self.assertEqual(student.institution, "دانشگاه شهید بهشتی")
        self.assertEqual(student.email, "sara@example.org")
        self.assertNotContains(resp, "<script>alert(1)</script>")
        self.assertNotContains(resp, "<img src=x onerror=alert(1)>")
        self.assertTrue(AuditLog.objects.filter(user=student, object_repr="ویرایش پروفایل کاربری").exists())

    def test_avatar_upload_sanitization_security_headers_and_cleanup(self):
        student = make_user("photo_user", User.Roles.STUDENT)
        self.client.force_login(student)

        # Reject fake SVG / polyglot HTML renamed to .png
        fake_svg = SimpleUploadedFile("evil.png", b"<svg onload=alert(1)><script>x</script></svg>", "image/png")
        bad_resp = self.client.post("/profile/", {"avatar_file": fake_svg})
        self.assertEqual(bad_resp.status_code, 400)
        student.refresh_from_db()
        self.assertFalse(bool(student.avatar))

        # Reject .svg extension directly
        svg_file = SimpleUploadedFile("bad.svg", b"<svg/>", "image/svg+xml")
        self.assertEqual(self.client.post("/profile/", {"avatar_file": svg_file}).status_code, 400)

        # Reject tiny image (< 32x32)
        tiny = _make_image("PNG", size=(16, 16))
        self.assertEqual(self.client.post("/profile/", {"avatar_file": tiny}).status_code, 400)

        # Reject oversized (> 2MB)
        huge = SimpleUploadedFile("big.jpg", b"\xff\xd8\xff" + (b"0" * (2 * 1024 * 1024 + 50)), "image/jpeg")
        self.assertEqual(self.client.post("/profile/", {"avatar_file": huge}).status_code, 400)

        # Valid JPEG with EXIF payload must be re-encoded to 320x320 clean WebP without EXIF
        good = _make_image("JPEG", size=(640, 480), with_exif=True, ext="jpg")
        with self.captureOnCommitCallbacks(execute=True):
            ok_resp = self.client.post("/profile/", {"avatar_file": good}, follow=True)
        self.assertEqual(ok_resp.status_code, 200)
        student.refresh_from_db()
        self.assertTrue(student.avatar.name.startswith("avatars/"))
        self.assertTrue(student.avatar.name.endswith(".webp"))
        saved_path = self.media_root / student.avatar.name
        self.assertTrue(saved_path.exists())

        with Image.open(saved_path) as stored:
            self.assertEqual(stored.format, "WEBP")
            self.assertEqual(stored.size, (320, 320))
            self.assertFalse(stored.getexif())

        # Check strict headers on /profile/avatar/
        av_resp = self.client.get("/profile/avatar/")
        self.assertEqual(av_resp.status_code, 200)
        self.assertEqual(av_resp["Content-Type"], "image/webp")
        self.assertEqual(av_resp["X-Content-Type-Options"], "nosniff")
        self.assertEqual(av_resp["Content-Security-Policy"], "default-src 'none'; sandbox")

        # Removing avatar cleans up disk file
        with self.captureOnCommitCallbacks(execute=True):
            rm_resp = self.client.post("/profile/", {"remove_avatar": "on"}, follow=True)
        self.assertEqual(rm_resp.status_code, 200)
        student.refresh_from_db()
        self.assertFalse(bool(student.avatar))
        self.assertFalse(saved_path.exists())

    def test_live_game_scoring_works_after_signup_and_appears_in_profile(self):
        admin_user = User.objects.create_superuser("super_tester", password=None)
        self.client.force_login(admin_user)
        # Even superadmin/staff can play, receive csrftoken cookie, save scores, and see them in profile
        game = self.client.get("/quantum-yalda/opto-mouse-maze/")
        self.assertEqual(game.status_code, 200)
        self.assertIn("csrftoken", game.cookies)
        self.assertContains(game, 'data-authenticated="1"')

        resp = self.client.post(
            "/quantum-yalda/opto-mouse-maze/score/",
            data='{"level":1,"time_ms":4200,"pulses":5,"deaths":0,"optical_saved":true}',
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        payload = resp.json()
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["level_scores"]["1"], payload["level_score"])
        self.assertEqual(OptoMazeScore.objects.get(user=admin_user).total_score, payload["total_score"])

        profile = self.client.get("/profile/")
        self.assertEqual(profile.status_code, 200)
        self.assertContains(profile, str(payload["total_score"]).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")))
