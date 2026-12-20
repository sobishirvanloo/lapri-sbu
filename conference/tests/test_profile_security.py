"""Security and functional verification tests for header auth bar, user profile, avatar upload, and live game scoring."""
import json
import re
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from asgiref.sync import async_to_sync
from channels.testing import WebsocketCommunicator
from django.core import signing
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image

from accounts.models import User
from audit.models import AuditLog
from config.asgi import application
from content.models import YaldaSection
from content.yalda_models import OptoMazeAttempt, OptoMazeScore, YaldaEntry, YaldaSignup, YaldaVote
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
        self.assertFalse(student.avatar)
        self.assertTrue(student.pending_avatar.name.startswith("avatars/"))
        from accounts.photo_moderation import approve_avatar
        with self.captureOnCommitCallbacks(execute=True):
            approve_avatar(student.pk)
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

        with patch("content.yalda.time.time", return_value=1000.0):
            start = self.client.post(
                "/quantum-yalda/opto-mouse-maze/start/",
                data='{"level":1}',
                content_type="application/json",
            )
            self.assertEqual(start.status_code, 200)
            token = start.json()["run_token"]
        def _valid_replay(lvl_id, elapsed_s, variant=None, *, risk=False, mirror_first=True):
            if lvl_id == 1:
                pts = [
                    (1.5, 1.5), (1.5, 2.5), (1.5, 3.5), (2.5, 3.5), (3.5, 3.5),
                    (4.5, 3.5), (5.5, 3.5), (5.5, 4.5), (5.5, 5.5), (6.5, 5.5),
                    (7.5, 5.5), (8.5, 5.5), (9.5, 5.5), (10.5, 5.5), (11.5, 5.5),
                    (12.5, 5.5), (13.5, 5.5), (14.5, 5.5), (14.5, 6.5), (14.5, 7.5), (14.5, 8.5),
                ]
                placed = []
            else:
                pts = (
                    [(1.5, 1.5), (1.5, 2.5), (1.5, 3.5), (1.5, 4.5), (1.5, 5.5), (2.5, 5.5),
                     (3.5, 5.5), (4.5, 5.5), (5.5, 5.5), (6.5, 5.5), (6.5, 6.5), (7.5, 6.5),
                     (8.5, 6.5), (8.5, 7.5), (9.5, 7.5), (10.5, 7.5), (11.5, 7.5), (12.5, 7.5),
                     (13.5, 7.5), (14.5, 7.5), (14.5, 8.5)]
                    if risk else
                    [(1.5, 1.5), (1.5, 2.5), (1.5, 3.5), (1.5, 4.5), (1.5, 5.5), (2.5, 5.5),
                     (3.5, 5.5), (4.5, 5.5), (5.5, 5.5), (6.5, 5.5), (7.5, 5.5), (8.5, 5.5),
                     (9.5, 5.5), (10.5, 5.5), (11.5, 5.5), (12.5, 5.5), (13.5, 5.5), (14.5, 5.5),
                     (14.5, 6.5), (14.5, 7.5), (14.5, 8.5)]
                )
                pwr = (variant or {}).get("power", 100)
                nd_map = {
                    100: ["nd_03", "nd_05"],
                    120: ["nd_03", "nd_05"],
                    200: ["nd_03", "nd_10"],
                    250: ["nd_05", "nd_10"],
                    500: ["nd_03", "nd_05", "nd_10"],
                }
                nds = nd_map.get(pwr, ["nd_03", "nd_05"])
                placed = [{"cx": 4 + i, "cy": 3, "kind": k, "angle": 0} for i, k in enumerate(nds)]
                placed.append({"cx": 9, "cy": 3, "kind": "mirror", "angle": 135})
            n = len(pts)
            frames = [
                {"t": round(elapsed_s * i / (n - 1), 2), "x": p[0], "y": p[1], "a": 0.0}
                for i, p in enumerate(pts)
            ]
            optics = [{"t": 0.0, "placed": placed}]
            return {"frames": frames, "optics": optics}

        with patch("content.yalda.time.time", return_value=1004.2):
            resp = self.client.post(
                "/quantum-yalda/opto-mouse-maze/score/",
                data=json.dumps({
                    "level": 1,
                    "run_token": token,
                    "time_ms": 4200,
                    "pulses": 5,
                    "laser_hits": 0,
                    "detector_burns": 0,
                    "overheats": 0,
                    "elements_used": 0,
                    "replay_data": _valid_replay(1, 4.2),
                }),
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

    def test_game_requires_login_with_alerts_and_top3_avatars_are_secure(self):
        # 1. Anonymous user sees login alert triggers on landing & locked overlay + auto-toast on game page
        anon_landing = self.client.get("/quantum-yalda/")
        self.assertEqual(anon_landing.status_code, 200)
        self.assertContains(anon_landing, 'data-login-alert="لطفاً ابتدا در سایت لاگین کنید."')
        self.assertEqual(anon_landing.content.decode("utf-8").count("<fieldset disabled"), 2)

        anon_game = self.client.get("/quantum-yalda/opto-mouse-maze/")
        self.assertEqual(anon_game.status_code, 200)
        self.assertContains(anon_game, 'data-authenticated="0"')
        self.assertContains(anon_game, "opto-stage--locked")
        self.assertContains(anon_game, "opto-login-overlay")
        self.assertContains(anon_game, 'data-auto-toast="لطفاً ابتدا در سایت لاگین کنید."')

        # Unauthenticated score POST redirects to login and saves nothing
        anon_post = self.client.post(
            "/quantum-yalda/opto-mouse-maze/score/",
            data='{"level":1,"time_ms":2000,"pulses":2,"deaths":0,"optical_saved":true}',
            content_type="application/json",
        )
        self.assertEqual(anon_post.status_code, 302)
        self.assertEqual(OptoMazeScore.objects.count(), 0)

        # 2. Seed 4 maze players with uploaded profile avatars (ranks 1..4) and 1 golden photo Top-1 winner
        players = []
        for idx, score_val in enumerate((4500, 3200, 2100, 900), start=1):
            user = make_user(f"player_{idx}", User.Roles.STUDENT, first_name="کاربر", last_name=str(idx))
            self.client.force_login(user)
            with self.captureOnCommitCallbacks(execute=True):
                self.client.post("/profile/", {"avatar_file": _make_image("PNG", size=(96, 96))})
                from accounts.photo_moderation import approve_avatar
                approve_avatar(user.pk)
            user.refresh_from_db()
            OptoMazeScore.objects.create(user=user, total_score=score_val, max_level=3, best_time_ms=1000 * idx)
            players.append(user)

        golden = YaldaSection.objects.get(key="golden")
        golden.winners.all().delete()
        voter = make_user("voter_one", User.Roles.STUDENT, first_name="رأی", last_name="دهنده")
        entry = YaldaEntry.objects.create(
            user=players[0],
            section=golden,
            title="فوتون یکم",
            image=SimpleUploadedFile("work.webp", _make_image("PNG", size=(120, 120)).read(), content_type="image/png"),
        )
        YaldaVote.objects.create(user=voter, section=golden, entry=entry, slot=1)

        self.client.logout()

        # 3. Leaderboard JSON exposes signed avatar URLs ONLY for Top 3 (Rank 4 stays empty)
        lb = self.client.get("/quantum-yalda/opto-mouse-maze/leaderboard/")
        self.assertEqual(lb.status_code, 200)
        leaders = lb.json()["leaderboard"]
        self.assertEqual(len(leaders), 4)
        for rank_idx in range(3):
            self.assertTrue(leaders[rank_idx]["avatar_url"].startswith("/quantum-yalda/leader-avatar/"))
        self.assertEqual(leaders[3]["avatar_url"], "")

        # 4. Landing and game pages both include signed Top-3 avatar URLs
        landing = self.client.get("/quantum-yalda/")
        game_page = self.client.get("/quantum-yalda/opto-mouse-maze/")
        # Each page signs at render time; timestamped URLs may change across
        # a one-second boundary, so validate their signed identities instead.
        for page in (landing, game_page):
            tokens = re.findall(r'/quantum-yalda/leader-avatar/([^/"<>]+)/', page.content.decode())
            signed_ids = {signing.loads(token, salt='quantum-yalda-leader-avatar') for token in tokens}
            self.assertTrue({players[0].pk, players[2].pk}.issubset(signed_ids))
            self.assertNotIn(players[3].pk, signed_ids)

        # 5. Valid Top-3 avatar serves WebP with strict headers; forged Rank-4 / tampered tokens return 404
        av_resp = self.client.get(leaders[0]["avatar_url"])
        self.assertEqual(av_resp.status_code, 200)
        self.assertEqual(av_resp["Content-Type"], "image/webp")
        self.assertEqual(av_resp["X-Content-Type-Options"], "nosniff")
        self.assertEqual(av_resp["Content-Security-Policy"], "default-src 'none'; sandbox")

        forged_rank4_token = signing.dumps(players[3].pk, salt="quantum-yalda-leader-avatar")
        self.assertEqual(self.client.get(f"/quantum-yalda/leader-avatar/{forged_rank4_token}/").status_code, 404)
        self.assertEqual(self.client.get("/quantum-yalda/leader-avatar/tampered-token/").status_code, 404)

        # Removing Rank-1 user's avatar immediately returns 404 on that signed URL (no stale leak)
        self.client.force_login(players[0])
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post("/profile/", {"remove_avatar": "on"})
        self.client.logout()
        self.assertEqual(self.client.get(leaders[0]["avatar_url"]).status_code, 404)

    def _build_valid_replay(self, level, elapsed_s, variant=None, *, risk=False, force_placed=None, laser_hits=0, detector_burns=0):
        if level == 1:
            pts = [
                (1.5, 1.5), (1.5, 2.5), (1.5, 3.5), (2.5, 3.5), (3.5, 3.5),
                (4.5, 3.5), (5.5, 3.5), (5.5, 4.5), (5.5, 5.5), (6.5, 5.5),
                (7.5, 5.5), (8.5, 5.5), (9.5, 5.5), (10.5, 5.5), (11.5, 5.5),
                (12.5, 5.5), (13.5, 5.5), (14.5, 5.5), (14.5, 6.5), (14.5, 7.5), (14.5, 8.5),
            ]
            placed = [] if force_placed is None else force_placed
        elif level == 8:
            pts = [
                (1.5, 1.5), (1.5, 2.5), (1.5, 3.5), (1.5, 4.5), (1.5, 5.5),
                (2.5, 5.5), (2.5, 6.5), (2.5, 7.5), (2.5, 8.5), (3.5, 8.5),
                (4.5, 8.5), (5.5, 8.5), (6.5, 8.5), (7.5, 8.5), (8.5, 8.5),
                (9.5, 8.5), (10.5, 8.5), (11.5, 8.5), (12.5, 8.5), (13.5, 8.5), (14.5, 8.5),
            ]
            if force_placed is not None:
                placed = force_placed
            else:
                d1t = (variant or {}).get("d1_target", 30)
                pang = {30: 30, 20: 45, 25: 60, 15: 90}.get(d1t, 30)
                placed = [
                    {"cx": 5, "cy": 3, "kind": "splitter", "angle": 45},
                    {"cx": 8, "cy": 3, "kind": "polarizer", "angle": pang},
                    {"cx": 5, "cy": 6, "kind": "mirror", "angle": 45},
                ]
        else:
            pts = (
                [(1.5, 1.5), (1.5, 2.5), (1.5, 3.5), (1.5, 4.5), (1.5, 5.5), (2.5, 5.5),
                 (3.5, 5.5), (4.5, 5.5), (5.5, 5.5), (6.5, 5.5), (6.5, 6.5), (7.5, 6.5),
                 (8.5, 6.5), (8.5, 7.5), (9.5, 7.5), (10.5, 7.5), (11.5, 7.5), (12.5, 7.5),
                 (13.5, 7.5), (14.5, 7.5), (14.5, 8.5)]
                if risk else
                [(1.5, 1.5), (1.5, 2.5), (1.5, 3.5), (1.5, 4.5), (1.5, 5.5), (2.5, 5.5),
                 (3.5, 5.5), (4.5, 5.5), (5.5, 5.5), (6.5, 5.5), (7.5, 5.5), (8.5, 5.5),
                 (9.5, 5.5), (10.5, 5.5), (11.5, 5.5), (12.5, 5.5), (13.5, 5.5), (14.5, 5.5),
                 (14.5, 6.5), (14.5, 7.5), (14.5, 8.5)]
            )
            if force_placed is not None:
                placed = force_placed
            else:
                pwr = (variant or {}).get("power", 100)
                nd_map = {
                    100: ["nd_03", "nd_05"],
                    120: ["nd_03", "nd_05"],
                    200: ["nd_03", "nd_10"],
                    250: ["nd_05", "nd_10"],
                    500: ["nd_03", "nd_05", "nd_10"],
                }
                nds = nd_map.get(pwr, ["nd_03", "nd_05"])
                placed = [{"cx": 4 + i, "cy": 3, "kind": k, "angle": 0} for i, k in enumerate(nds)]
                placed.append({"cx": 9, "cy": 3, "kind": "mirror", "angle": 135})
        prefix = []
        if laser_hits + detector_burns > 0:
            prefix = [(1.5, 1.5), (2.5, 1.5), (1.5, 1.5)]
        all_pts = prefix + pts
        n = len(all_pts)
        frames = [
            {"t": round(elapsed_s * i / max(1, n - 1), 2), "x": p[0], "y": p[1], "a": 0.0}
            for i, p in enumerate(all_pts)
        ]
        return {"frames": frames, "optics": [{"t": 0.0, "placed": placed}]}

    def _start_and_submit(self, level, elapsed_s, *, pulses=6, laser_hits=0, detector_burns=0, overheats=0, elements_used=0, replay_data=None):
        with patch("content.yalda.time.time", return_value=1000.0):
            start = self.client.post(
                "/quantum-yalda/opto-mouse-maze/start/",
                data=json.dumps({"level": level}),
                content_type="application/json",
            )
            self.assertEqual(start.status_code, 200)
            s_json = start.json()
            token = s_json["run_token"]
            variant = s_json.get("variant")
        rep = replay_data if replay_data is not None else self._build_valid_replay(
            level, elapsed_s, variant, laser_hits=laser_hits, detector_burns=detector_burns
        )
        with patch("content.yalda.time.time", return_value=1000.0 + elapsed_s):
            return token, self.client.post(
                "/quantum-yalda/opto-mouse-maze/score/",
                data=json.dumps({
                    "level": level,
                    "run_token": token,
                    "time_ms": int(elapsed_s * 1000),
                    "pulses": pulses,
                    "laser_hits": laser_hits,
                    "detector_burns": detector_burns,
                    "overheats": overheats,
                    "elements_used": elements_used,
                    "replay_data": rep,
                }),
                content_type="application/json",
            )

    def test_strict_game_rules_speed_attempts_anticheat_and_websocket(self):
        student = make_user("strict_gamer", User.Roles.STUDENT, first_name="امیر", last_name="پارسا")
        other_user = make_user("other_gamer", User.Roles.STUDENT, first_name="سارا", last_name="احمدی")
        self.client.force_login(student)

        page = self.client.get("/quantum-yalda/opto-mouse-maze/")
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "opto-canvas-fullscreen")
        self.assertContains(page, "opto-zoom-in")
        self.assertContains(page, "opto-tools-dock")
        self.assertContains(page, "opto-briefing")
        self.assertContains(page, "opto-board-tabs")
        self.assertContains(page, "hud-heat")
        self.assertContains(page, "opto-pause-btn")
        self.assertContains(page, "opto-exit-btn")
        self.assertContains(page, "opto-pause-overlay")
        self.assertContains(page, "hud-heat-meter")
        self.assertNotContains(page, "opto-save-status")
        self.assertNotContains(page, "opto-legend-grid")
        self.assertContains(page, "data-start-url")
        self.assertContains(page, "data-pause-url")
        self.assertContains(page, "data-ws-url")
        self.assertNotContains(page, "مسدودکننده پرتو")

        # 1. Missing, tampered, or mismatched run_token is rejected
        no_tok = self.client.post(
            "/quantum-yalda/opto-mouse-maze/score/",
            data='{"level":1,"time_ms":5000,"pulses":8}',
            content_type="application/json",
        )
        self.assertEqual(no_tok.status_code, 400)
        self.assertEqual(no_tok.json()["error"], "missing_run_token")

        bad_tok = self.client.post(
            "/quantum-yalda/opto-mouse-maze/score/",
            data='{"level":1,"run_token":"forged.sig","time_ms":5000,"pulses":8}',
            content_type="application/json",
        )
        self.assertEqual(bad_tok.status_code, 400)
        self.assertEqual(bad_tok.json()["error"], "invalid_run_token")

        # Another user cannot reuse student's run_token (IDOR protection)
        with patch("content.yalda.time.time", return_value=1000.0):
            s_tok = self.client.post(
                "/quantum-yalda/opto-mouse-maze/start/",
                data='{"level":1}',
                content_type="application/json",
            ).json()["run_token"]
        self.client.force_login(other_user)
        with patch("content.yalda.time.time", return_value=1010.0):
            stolen = self.client.post(
                "/quantum-yalda/opto-mouse-maze/score/",
                data=json.dumps({"level": 1, "run_token": s_tok, "time_ms": 10000, "pulses": 8}),
                content_type="application/json",
            )
        self.assertEqual(stolen.status_code, 403)
        self.assertEqual(stolen.json()["error"], "token_mismatch")

        # 2. Unreasonably fast server completion is rejected (anti-speed-hack)
        self.client.force_login(student)
        _, too_fast = self._start_and_submit(1, 0.2)
        self.assertEqual(too_fast.status_code, 400)
        self.assertEqual(too_fast.json()["error"], "too_fast")

        # 3. Over-inventory elements_used is rejected
        _, bad_el = self._start_and_submit(1, 5.0, elements_used=3)
        self.assertEqual(bad_el.status_code, 400)
        self.assertEqual(bad_el.json()["error"], "out_of_range")

        # 4. No Timeout Loss + 2 Official Attempts Cap + 3rd Practice Attempt
        tok1, slow_ok = self._start_and_submit(1, 120.0, pulses=12, laser_hits=1, detector_burns=0, overheats=1)
        self.assertEqual(slow_ok.status_code, 200)
        d1 = slow_ok.json()
        self.assertTrue(d1["ok"])
        self.assertTrue(d1["is_official"])
        self.assertEqual(d1["official_used"], 1)
        self.assertEqual(d1["breakdown"]["laser_penalty"], 150)
        self.assertEqual(d1["breakdown"]["overheat_penalty"], 100)

        # Replay of the exact same single-use run_token is rejected
        with patch("content.yalda.time.time", return_value=1130.0):
            replay = self.client.post(
                "/quantum-yalda/opto-mouse-maze/score/",
                data=json.dumps({"level": 1, "run_token": tok1, "time_ms": 120000, "pulses": 12}),
                content_type="application/json",
            )
        self.assertEqual(replay.status_code, 400)
        self.assertEqual(replay.json()["error"], "replay_detected")

        # 2nd Official Attempt (faster & clean) replaces max official score
        _, fast_ok = self._start_and_submit(1, 6.0, pulses=6, laser_hits=0, detector_burns=0, overheats=0)
        self.assertEqual(fast_ok.status_code, 200)
        d2 = fast_ok.json()
        self.assertTrue(d2["is_official"])
        self.assertEqual(d2["official_used"], 2)
        self.assertGreater(d2["breakdown"]["time_bonus"], d1["breakdown"]["time_bonus"])
        self.assertGreater(d2["level_score"], d1["level_score"])
        self.assertEqual(d2["total_score"], d2["level_score"])

        # 3rd Attempt becomes Practice Mode -> does NOT raise official total_score!
        _, prac_ok = self._start_and_submit(1, 2.0, pulses=1, laser_hits=0, detector_burns=0, overheats=0)
        self.assertEqual(prac_ok.status_code, 200)
        d3 = prac_ok.json()
        self.assertFalse(d3["is_official"])
        self.assertTrue(d3["is_practice"])
        self.assertEqual(d3["total_score"], d2["total_score"])
        self.assertEqual(OptoMazeAttempt.objects.filter(user=student, level=1, is_official=True).count(), 2)
        self.assertEqual(OptoMazeAttempt.objects.filter(user=student, level=1, is_official=False).count(), 1)

        # 5. Sequential progression lock + Pause/Resume + Server-side Anti-Cheat verification
        # Cannot jump directly to Level 7 when student only cleared Level 1!
        locked_lvl = self.client.post("/quantum-yalda/opto-mouse-maze/start/", data='{"level":7}', content_type="application/json")
        self.assertEqual(locked_lvl.status_code, 403)
        self.assertEqual(locked_lvl.json()["error"], "level_locked")

        # Unlock up to Level 7 on student record so Level 7 tests proceed cleanly
        OptoMazeScore.objects.filter(user=student).update(max_level=6)
        # Missing replay_data / teleport / wall-clip / invalid optics are ALL rejected on server!
        with patch("content.yalda.time.time", return_value=1000.0):
            s_l7 = self.client.post("/quantum-yalda/opto-mouse-maze/start/", data='{"level":7}', content_type="application/json").json()
        with patch("content.yalda.time.time", return_value=1020.0):
            bad_wall = self.client.post(
                "/quantum-yalda/opto-mouse-maze/score/",
                data=json.dumps({
                    "level": 7, "run_token": s_l7["run_token"], "time_ms": 20000, "pulses": 15,
                    "replay_data": {"frames": [{"t": 0, "x": 1.5, "y": 1.5, "a": 0}, {"t": 20, "x": 14.5, "y": 8.5, "a": 0}], "optics": []},
                }),
                content_type="application/json",
            )
        self.assertEqual(bad_wall.status_code, 400)
        self.assertEqual(bad_wall.json()["error"], "invalid_optical_solution")

        with patch("content.yalda.time.time", return_value=1000.0):
            s_l1_wall = self.client.post("/quantum-yalda/opto-mouse-maze/start/", data='{"level":1}', content_type="application/json").json()
        with patch("content.yalda.time.time", return_value=1005.0):
            wall_cheat = self.client.post(
                "/quantum-yalda/opto-mouse-maze/score/",
                data=json.dumps({
                    "level": 1, "run_token": s_l1_wall["run_token"], "time_ms": 5000, "pulses": 5,
                    "replay_data": {"frames": [{"t": 0, "x": 1.5, "y": 1.5, "a": 0}, {"t": 5, "x": 14.5, "y": 8.5, "a": 0}], "optics": []},
                }),
                content_type="application/json",
            )
        self.assertEqual(wall_cheat.status_code, 400)
        self.assertEqual(wall_cheat.json()["error"], "teleport_detected")

        # Server Pause/Resume tracks paused_ms; cannot submit score while paused or spoof shorter client_time_ms!
        with patch("content.yalda.time.time", return_value=2000.0):
            s_pause = self.client.post("/quantum-yalda/opto-mouse-maze/start/", data='{"level":1}', content_type="application/json").json()
        with patch("content.yalda.time.time", return_value=2002.0):
            p_on = self.client.post(
                "/quantum-yalda/opto-mouse-maze/pause/",
                data=json.dumps({"run_token": s_pause["run_token"], "action": "pause"}),
                content_type="application/json",
            )
            self.assertEqual(p_on.status_code, 200)
            self.assertTrue(p_on.json()["paused"])
        with patch("content.yalda.time.time", return_value=2010.0):
            still_paused = self.client.post(
                "/quantum-yalda/opto-mouse-maze/score/",
                data=json.dumps({"level": 1, "run_token": s_pause["run_token"], "time_ms": 2000, "pulses": 6, "replay_data": self._build_valid_replay(1, 2.0)}),
                content_type="application/json",
            )
            self.assertEqual(still_paused.status_code, 400)
            self.assertEqual(still_paused.json()["error"], "run_still_paused")
        with patch("content.yalda.time.time", return_value=2032.0):
            p_off = self.client.post(
                "/quantum-yalda/opto-mouse-maze/pause/",
                data=json.dumps({"run_token": s_pause["run_token"], "action": "resume"}),
                content_type="application/json",
            )
            self.assertEqual(p_off.status_code, 200)
            self.assertEqual(p_off.json()["paused_ms"], 30000)
        with patch("content.yalda.time.time", return_value=2037.0):
            tampered_t = self.client.post(
                "/quantum-yalda/opto-mouse-maze/score/",
                data=json.dumps({"level": 1, "run_token": s_pause["run_token"], "time_ms": 1500, "pulses": 6, "replay_data": self._build_valid_replay(1, 1.5)}),
                content_type="application/json",
            )
            self.assertEqual(tampered_t.status_code, 400)
            self.assertEqual(tampered_t.json()["error"], "time_tampered")
        with patch("content.yalda.time.time", return_value=2037.0):
            ok_after_pause = self.client.post(
                "/quantum-yalda/opto-mouse-maze/score/",
                data=json.dumps({"level": 1, "run_token": s_pause["run_token"], "time_ms": 7000, "pulses": 6, "replay_data": self._build_valid_replay(1, 7.0)}),
                content_type="application/json",
            )
            self.assertEqual(ok_after_pause.status_code, 200)
            self.assertEqual(ok_after_pause.json()["breakdown"]["time_ms"], 7000)

        # Optical efficiency & burnout penalties on Level 7 + server-computed elements_used anti-cheat
        OptoMazeScore.objects.filter(user=student).update(max_level=6)
        _, opt_eff = self._start_and_submit(7, 20.0, pulses=15, elements_used=0)
        self.assertEqual(opt_eff.status_code, 200)
        att_eff = OptoMazeAttempt.objects.filter(user=student, level=7).order_by("pk").first()
        self.assertGreaterEqual(att_eff.elements_used, 3)

        # Even if client submits 2 detector_burns during run before locking valid optics, server applies -400 burnout penalty
        _, opt_burn = self._start_and_submit(7, 20.0, pulses=15, detector_burns=2, elements_used=4)
        self.assertEqual(opt_burn.status_code, 200)
        self.assertEqual(opt_burn.json()["breakdown"]["burn_penalty"], 400)
        self.assertGreater(opt_eff.json()["level_score"], opt_burn.json()["level_score"])

        # 6. Per-level leaderboard + live WebSocket broadcast verification
        self.assertEqual(len(opt_eff.json()["per_level"]["7"]), 1)
        self.assertEqual(opt_eff.json()["per_level"]["7"][0]["name"], "امیر پارسا")

        from asgiref.sync import sync_to_async

        def submit_with_commit():
            with self.captureOnCommitCallbacks(execute=True):
                _, ws_resp = self._start_and_submit(8, 25.0, pulses=20, elements_used=3)
                self.assertEqual(ws_resp.status_code, 200)

        async def run_ws_clean():
            ws_app = application.application_mapping["websocket"]
            allowed = list(getattr(ws_app, "allowed_origins", []) or ["127.0.0.1"])
            host = "127.0.0.1" if "*" in allowed or "127.0.0.1" in allowed else allowed[0].lstrip(".")
            communicator = WebsocketCommunicator(
                application,
                "/ws/opto-maze/",
                headers=[(b"origin", f"https://{host}".encode()), (b"host", host.encode())],
            )
            connected, _ = await communicator.connect()
            self.assertTrue(connected)
            await sync_to_async(submit_with_commit)()
            msg = await communicator.receive_json_from(timeout=3)
            self.assertEqual(msg["type"], "leaderboard_update")
            self.assertEqual(msg["top3"][0]["name"], "امیر پارسا")
            self.assertTrue(len(msg["per_level"]["8"]) >= 1)
            await communicator.disconnect()

        with override_settings(
            CHANNEL_LAYERS={"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}},
        ):
            async_to_sync(run_ws_clean)()

    def _expand_safe_path(self, waypoints, total_s):
        pts = [(waypoints[0][0] + 0.5, waypoints[0][1] + 0.5)]
        for x2, y2 in waypoints[1:]:
            cx, cy = int(pts[-1][0] - 0.5), int(pts[-1][1] - 0.5)
            while cx != x2 or cy != y2:
                if cx != x2:
                    cx += 1 if x2 > cx else -1
                elif cy != y2:
                    cy += 1 if y2 > cy else -1
                pts.append((cx + 0.5, cy + 0.5))
        n = len(pts)
        return [
            {"t": round(total_s * i / max(1, n - 1), 2), "x": p[0], "y": p[1], "a": 0.0}
            for i, p in enumerate(pts)
        ]

    def _solution_optics_for_variant(self, level_id, variant):
        from content.opto_solutions import STAGE_SOLUTIONS
        placed = [dict(o) for o in STAGE_SOLUTIONS[level_id]["optics"]]
        v = variant or {}
        if level_id == 7:
            placed = [o for o in placed if not str(o["kind"]).startswith("nd_")]
            pwr = v.get("power", 100)
            nd_map = {
                100: ["nd_03", "nd_05"],
                120: ["nd_03", "nd_05"],
                200: ["nd_03", "nd_10"],
                250: ["nd_05", "nd_10"],
                500: ["nd_03", "nd_05", "nd_10"],
            }
            for idx_k, kind in enumerate(nd_map.get(pwr, ["nd_03", "nd_05"])):
                placed.append({"cx": 4 + idx_k, "cy": 3, "kind": kind, "angle": 0})
        elif level_id == 8:
            # Find polarizer angle satisfying cos^2(theta - pol0) ~= d1_target / (power * 0.5)
            p_half = v.get("power", 80) * 0.5
            pol0 = v.get("pol", 0)
            tgt = v.get("d1_target", 30)
            for ang in range(0, 180, 15):
                import math
                if abs(p_half * (math.cos(math.radians(ang - pol0)) ** 2) - tgt) <= v.get("d1_tol", 2):
                    for o in placed:
                        if o["kind"] == "polarizer":
                            o["angle"] = ang
                    break
        elif level_id == 10:
            placed = [o for o in placed if not str(o["kind"]).startswith("nd_") and o["kind"] != "splitter"]
            p_g = v.get("p_green", 100)
            t_g = v.get("d_green_target", 16)
            g_map = {
                (100, 16): ["nd_03", "nd_05"],
                (100, 32): ["nd_05"],
                (120, 19): ["nd_03", "nd_05"],
                (60, 30): ["nd_03"],
            }
            for idx_k, kind in enumerate(g_map.get((p_g, t_g), ["nd_03", "nd_05"])):
                placed.append({"cx": 8 + idx_k, "cy": 2, "kind": kind, "angle": 0})
            p_r = v.get("p_red", 80)
            t_r = v.get("d_red_target", 30)
            pol0 = v.get("pol", 0)
            need_split = (p_r, t_r) in ((80, 30), (120, 15))
            if need_split:
                placed.append({"cx": 8, "cy": 5, "kind": "splitter", "angle": 45})
                p_in = p_r * 0.5
            else:
                p_in = p_r
            import math
            for ang in range(0, 180, 15):
                if abs(p_in * (math.cos(math.radians(ang - pol0)) ** 2) - t_r) <= v.get("d_red_tol", 2):
                    for o in placed:
                        if o["kind"] == "polarizer":
                            o["angle"] = ang
                    break
        return placed

    def test_all_ten_levels_sequential_unlock_stage3_gate_and_long_runs(self):
        from content.opto_solutions import STAGE_SOLUTIONS

        runner = make_user("seq_runner", User.Roles.STUDENT, first_name="مهدی", last_name="رضایی")
        self.client.force_login(runner)

        for lvl in range(1, 11):
            elapsed_s = 180.0 if lvl == 10 else (15.0 if lvl == 3 else 18.0)
            with patch("content.yalda.time.time", return_value=2000.0):
                start = self.client.post(
                    "/quantum-yalda/opto-mouse-maze/start/",
                    data=json.dumps({"level": lvl}),
                    content_type="application/json",
                )
                self.assertEqual(start.status_code, 200, f"Stage {lvl} start failed: {start.content}")
                s_json = start.json()
                token = s_json["run_token"]
                variant = s_json.get("variant")

            if lvl == 3:
                # 1. Bypassing plate P must still be rejected
                no_plate_frames = self._expand_safe_path([(1, 1), (5, 1), (5, 5), (14, 5), (14, 8)], elapsed_s)
                with patch("content.yalda.time.time", return_value=2000.0 + elapsed_s):
                    bad3 = self.client.post(
                        "/quantum-yalda/opto-mouse-maze/score/",
                        data=json.dumps({
                            "level": 3, "run_token": token, "time_ms": int(elapsed_s * 1000),
                            "pulses": 10, "replay_data": {"frames": no_plate_frames, "optics": [{"t": 0.0, "placed": []}]},
                        }),
                        content_type="application/json",
                    )
                self.assertEqual(bad3.status_code, 400)
                self.assertIn(bad3.json()["error"], ("gate_not_unlocked", "laser_beam_violation"))

                # Start fresh Stage 3 token & try crossing g3 BEFORE stepping on P -> must fail
                with patch("content.yalda.time.time", return_value=2100.0):
                    token = self.client.post(
                        "/quantum-yalda/opto-mouse-maze/start/",
                        data=json.dumps({"level": 3}),
                        content_type="application/json",
                    ).json()["run_token"]
                early_g3 = self._expand_safe_path(
                    [(1, 1), (5, 1), (5, 5), (14, 5), (14, 8), (14, 1), (14, 8)],
                    elapsed_s,
                )
                with patch("content.yalda.time.time", return_value=2100.0 + elapsed_s):
                    bad3_early = self.client.post(
                        "/quantum-yalda/opto-mouse-maze/score/",
                        data=json.dumps({
                            "level": 3, "run_token": token, "time_ms": int(elapsed_s * 1000),
                            "pulses": 12, "replay_data": {"frames": early_g3, "optics": [{"t": 0.0, "placed": []}]},
                        }),
                        content_type="application/json",
                    )
                self.assertEqual(bad3_early.status_code, 400)
                self.assertEqual(bad3_early.json()["error"], "laser_beam_violation")

                # Re-acquire valid Stage 3 token for the genuine run
                with patch("content.yalda.time.time", return_value=2200.0):
                    token = self.client.post(
                        "/quantum-yalda/opto-mouse-maze/start/",
                        data=json.dumps({"level": 3}),
                        content_type="application/json",
                    ).json()["run_token"]
                base_t = 2200.0
            else:
                base_t = 2000.0

            placed = self._solution_optics_for_variant(lvl, variant)
            frames = self._expand_safe_path(STAGE_SOLUTIONS[lvl]["safe_path"], elapsed_s)
            if lvl == 10:
                # Expand to >1200 frames (180s at 0.15s) verifying >620-frame long runs reach E intact
                densified = []
                for idx in range(len(frames) - 1):
                    f0, f1 = frames[idx], frames[idx + 1]
                    for sub in range(50):
                        frac = sub / 50.0
                        densified.append({
                            "t": round(f0["t"] + (f1["t"] - f0["t"]) * frac, 2),
                            "x": round(f0["x"] + (f1["x"] - f0["x"]) * frac, 2),
                            "y": round(f0["y"] + (f1["y"] - f0["y"]) * frac, 2),
                            "a": 0.0,
                        })
                densified.append(frames[-1])
                frames = densified
                self.assertGreater(len(frames), 900)

            with patch("content.yalda.time.time", return_value=base_t + elapsed_s):
                res = self.client.post(
                    "/quantum-yalda/opto-mouse-maze/score/",
                    data=json.dumps({
                        "level": lvl,
                        "run_token": token,
                        "time_ms": int(elapsed_s * 1000),
                        "pulses": max(6, len(frames) // 2),
                        "elements_used": len(placed),
                        "replay_data": {"frames": frames, "optics": [{"t": 0.0, "placed": placed}]},
                    }),
                    content_type="application/json",
                )
            self.assertEqual(res.status_code, 200, f"Stage {lvl} score failed: {res.content}")
            data = res.json()
            self.assertTrue(data["ok"])
            self.assertEqual(data["max_unlocked"], min(10, lvl + 1))

    def test_profile_shows_all_competitions_scorecards_without_idor(self):
        player = make_user("comp_hero", User.Roles.STUDENT, first_name="نگار", last_name="مرادی")
        other = make_user("other_user", User.Roles.STUDENT, first_name="سهراب", last_name="کاظمی")
        golden = YaldaSection.objects.get(key="golden")
        yalda_sec = YaldaSection.objects.get(key="yalda")

        # Seed golden visible entry for player + 1 lower-ranked entry for other + 2 votes for player
        g_entry = YaldaEntry.objects.create(
            user=player,
            section=golden,
            title="پرتو زرین",
            organization="آزمایشگاه لیزر",
            image=SimpleUploadedFile("g.webp", _make_image("PNG", size=(100, 100)).read(), content_type="image/png"),
        )
        YaldaEntry.objects.create(
            user=other,
            section=golden,
            title="نور دوم",
            organization="گروه اپتیک",
            image=SimpleUploadedFile("g2.webp", _make_image("PNG", size=(100, 100)).read(), content_type="image/png"),
        )
        voter1 = make_user("v1", User.Roles.STUDENT)
        voter2 = make_user("v2", User.Roles.STUDENT)
        YaldaVote.objects.create(user=voter1, section=golden, entry=g_entry, slot=1)
        YaldaVote.objects.create(user=voter2, section=golden, entry=g_entry, slot=1)

        # Seed hidden yalda entry for player + another visible yalda work that player voted for
        y_hidden = YaldaEntry.objects.create(
            user=player,
            section=yalda_sec,
            title="انار نوری",
            is_visible=False,
            image=SimpleUploadedFile("y1.webp", _make_image("PNG", size=(100, 100)).read(), content_type="image/png"),
        )
        y_other = YaldaEntry.objects.create(
            user=other,
            section=yalda_sec,
            title="طیف یلدایی",
            image=SimpleUploadedFile("y2.webp", _make_image("PNG", size=(100, 100)).read(), content_type="image/png"),
        )
        YaldaVote.objects.create(user=player, section=yalda_sec, entry=y_other, slot=1)

        YaldaSignup.objects.create(
            user=player,
            name="نگار مرادی",
            university="دانشگاه شهید بهشتی",
            contact="09121112233",
            level="advanced",
        )
        OptoMazeScore.objects.create(user=player, total_score=3100, max_level=2, level_scores={"1": 1500, "2": 1600})

        self.client.force_login(player)
        resp = self.client.get("/profile/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "profile-competitions")
        self.assertNotContains(resp, "کارنامه سایر مسابقات یلدای کوانتومی")
        self.assertContains(resp, 'data-comp-key="golden"')
        self.assertContains(resp, 'data-comp-key="yalda"')
        self.assertContains(resp, 'data-comp-key="innovation"')
        self.assertContains(resp, "پرتو زرین")
        self.assertContains(resp, "#۱ از ۲")
        self.assertContains(resp, f"/quantum-yalda/image/{g_entry.pk}/")
        # Hidden entry shows title & status, never leaks image URL
        self.assertContains(resp, "انار نوری")
        self.assertContains(resp, "عدم نمایش")
        self.assertNotContains(resp, f"/quantum-yalda/image/{y_hidden.pk}/")
        # Votes cast in yalda competition appear safely
        self.assertContains(resp, "طیف یلدایی")
        # Maze signup + innovation section appear
        self.assertContains(resp, "دانشگاه شهید بهشتی")
        self.assertContains(resp, "چالش نوآوری")

        # IDOR prevention: other_user's profile never displays player's works, votes, or signup
        self.client.force_login(other)
        other_resp = self.client.get("/profile/")
        self.assertEqual(other_resp.status_code, 200)
        self.assertNotContains(other_resp, "پرتو زرین")
        self.assertNotContains(other_resp, "انار نوری")
        self.assertNotContains(other_resp, "09121112233")
        self.assertContains(other_resp, "نور دوم")

    def test_golden_features_variants_badges_replay_and_top50_standings(self):
        # 1. Seed 50 players to verify dedicated /standings/ displays all 50 cleanly without leaking rank-4+ avatars
        for i in range(1, 52):
            u = make_user(f"top50_u{i}", User.Roles.STUDENT, first_name="کاربر", last_name=f"شماره{i}")
            OptoMazeScore.objects.create(
                user=u,
                total_score=6000 - i * 10,
                max_level=9,
                total_errors=i % 3,
                badges=["flawless", "sniper"] if i <= 3 else ["risk_taker"],
            )

        standings_all = self.client.get("/quantum-yalda/opto-mouse-maze/standings/")
        self.assertEqual(standings_all.status_code, 200)
        html = standings_all.content.decode("utf-8")
        self.assertContains(standings_all, "شماره50")
        self.assertNotContains(standings_all, "شماره51")
        self.assertContains(standings_all, "✨ بدون خطا")
        self.assertContains(standings_all, "🎯 تک‌تیرانداز فوتونی")

        # 2. Smart per-attempt randomization + badges multiplier + replay 2-attempt lock
        champ = make_user("replay_champ", User.Roles.STUDENT, first_name="کاوه", last_name="احمدی")
        challenger = make_user("replay_challenger", User.Roles.STUDENT, first_name="نگین", last_name="راد")
        OptoMazeScore.objects.create(user=champ, max_level=6, total_score=1000)
        OptoMazeScore.objects.create(user=challenger, max_level=6, total_score=1000)

        self.client.force_login(champ)
        with patch("content.yalda.time.time", return_value=1000.0):
            s1 = self.client.post("/quantum-yalda/opto-mouse-maze/start/", data='{"level":7}', content_type="application/json")
            self.assertEqual(s1.status_code, 200)
            s1_json = s1.json()
            self.assertIn("variant", s1_json)
            self.assertIn("power", s1_json["variant"])
            tok_c = s1_json["run_token"]
            var_c = s1_json["variant"]

        sample_replay = self._build_valid_replay(7, 12.0, var_c, risk=True)
        with patch("content.yalda.time.time", return_value=1012.0):
            r_win = self.client.post(
                "/quantum-yalda/opto-mouse-maze/score/",
                data=json.dumps({
                    "level": 7,
                    "run_token": tok_c,
                    "time_ms": 12000,
                    "pulses": 16,
                    "laser_hits": 0,
                    "detector_burns": 0,
                    "overheats": 0,
                    "elements_used": 3,
                    "first_shot_sniper": True,
                    "took_risk_path": False,  # even False in JSON is overridden cleanly by server trajectory detection!
                    "replay_data": sample_replay,
                }),
                content_type="application/json",
            )
        self.assertEqual(r_win.status_code, 200)
        wj = r_win.json()
        self.assertEqual(wj["badges"], ["flawless", "sniper", "risk_taker"])
        self.assertGreater(wj["breakdown"]["flawless_bonus"], 0)
        self.assertGreater(wj["breakdown"]["sniper_bonus"], 0)
        self.assertTrue(wj["replay_available"]["7"])

        # Challenger has 0 official attempts on Level 7 -> Replay endpoint MUST reject with 403!
        self.client.force_login(challenger)
        locked0 = self.client.get("/quantum-yalda/opto-mouse-maze/replay/7/")
        self.assertEqual(locked0.status_code, 403)
        self.assertEqual(locked0.json()["error"], "complete_two_attempts_first")

        # After 1st official attempt on Level 7 -> STILL 403!
        self._start_and_submit(7, 25.0, pulses=20, elements_used=3)
        locked1 = self.client.get("/quantum-yalda/opto-mouse-maze/replay/7/")
        self.assertEqual(locked1.status_code, 403)

        # After 2nd official attempt on Level 7 -> Replay UNLOCKS cleanly (200) returning champion's run!
        self._start_and_submit(7, 24.0, pulses=18, elements_used=3)
        unlocked = self.client.get("/quantum-yalda/opto-mouse-maze/replay/7/")
        self.assertEqual(unlocked.status_code, 200)
        uj = unlocked.json()
        self.assertTrue(uj["ok"])
        self.assertEqual(uj["champion_name"], "کاوه احمدی")
        self.assertGreaterEqual(len(uj["replay_data"]["frames"]), 20)
        self.assertIn(uj["replay_data"]["optics"][0]["placed"][0]["kind"], ("nd_03", "nd_05"))

        # Stage-specific standings page shows Level 7 champions cleanly
        st7 = self.client.get("/quantum-yalda/opto-mouse-maze/standings/?level=7")
        self.assertEqual(st7.status_code, 200)
        self.assertContains(st7, "کاوه احمدی")

    def test_superadmin_only_schematic_solutions_view(self):
        from content.opto_solutions import build_stage_schematics
        from tests.helpers import make_staff_admin

        guides = build_stage_schematics()
        self.assertEqual(len(guides), 10)
        for gid in (4, 5, 6, 7, 8, 9, 10):
            g = next(item for item in guides if item["id"] == gid)
            self.assertTrue(len(g["optics"]) >= 1)
            self.assertTrue(len(g["rays"]) >= 1)

        # Anonymous user is redirected to login
        anon_resp = self.client.get("/creator/admin/opto-maze-solutions/")
        self.assertEqual(anon_resp.status_code, 302)
        self.assertIn("/creator/admin/login/", anon_resp["Location"])

        # Student, Professor, Reviewer, Support Agent, and EVEN staff Admins get 403 Forbidden!
        forbidden_roles = [
            make_user("sol_stu", User.Roles.STUDENT),
            make_user("sol_prof", User.Roles.PROFESSOR),
            make_user("sol_rev", User.Roles.REVIEWER),
            make_user("sol_sup", User.Roles.SUPPORT_AGENT),
            make_staff_admin("sol_cre", User.Roles.CREATOR_ADMIN, "creator_admins"),
            make_staff_admin("sol_sad", User.Roles.STUDENT_ADMIN, "student_admins"),
            make_staff_admin("sol_rad", User.Roles.REVIEWER_ADMIN, "reviewer_admins"),
        ]
        for u in forbidden_roles:
            self.client.force_login(u)
            r_sol = self.client.get("/creator/admin/opto-maze-solutions/")
            self.assertEqual(r_sol.status_code, 403, f"Expected 403 for {u.role}")
            r_game = self.client.get("/quantum-yalda/opto-mouse-maze/")
            self.assertNotContains(r_game, "/creator/admin/opto-maze-solutions/")

        # creator_admin CAN open /creator/admin/ (200) yet STILL sees NO schematic link and gets 403 on solutions
        self.client.force_login(forbidden_roles[4])
        r_cre_dash = self.client.get("/creator/admin/")
        self.assertEqual(r_cre_dash.status_code, 200)
        self.assertNotContains(r_cre_dash, "/creator/admin/opto-maze-solutions/")

        # Only Super Admin gets 200 OK + all 10 stage schematics + topbar/admin links
        super_user = make_user("sol_root", User.Roles.SUPERADMIN, is_staff=True, is_superuser=True)
        self.client.force_login(super_user)
        r_ok = self.client.get("/creator/admin/opto-maze-solutions/")
        self.assertEqual(r_ok.status_code, 200)
        self.assertIn("no-store", r_ok["Cache-Control"])
        self.assertContains(r_ok, "مرحله 1 — پالس نخست")
        self.assertContains(r_ok, "مرحله 10 — فینال استاد فوتونیک")
        self.assertContains(r_ok, "1064 nm IR")
        self.assertContains(r_ok, "ND 0.3 + ND 1.0")
        self.assertContains(r_ok, "θ=90°")

        r_admin = self.client.get("/creator/admin/")
        self.assertContains(r_admin, "/creator/admin/opto-maze-solutions/")
        r_game_su = self.client.get("/quantum-yalda/opto-mouse-maze/")
        self.assertContains(r_game_su, "/creator/admin/opto-maze-solutions/")

        # Bundled opto_levels.json MUST match opto_maze.js LEVELS and work with DEBUG=False without conference-root
        import re
        from content.opto_solutions import _load_opto_levels

        js_src = (Path(__file__).resolve().parents[2] / "conference-root" / "assets" / "js" / "opto_maze.js").read_text(encoding="utf-8")
        js_levels = json.loads(re.search(r"var LEVELS = (\[[\s\S]*?\n\]);", js_src).group(1))
        self.assertEqual(_load_opto_levels(), js_levels)

        _load_opto_levels.cache_clear()
        with override_settings(DEBUG=False, BASE_DIR=Path("/tmp/nonexistent-conference-dir")):
            r_prod = self.client.get("/creator/admin/opto-maze-solutions/")
            self.assertEqual(r_prod.status_code, 200)
