"""Security and functional verification tests for header auth bar, user profile, avatar upload, and live game scoring."""
import json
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
        self.assertContains(landing, leaders[0]["avatar_url"])
        self.assertContains(landing, leaders[2]["avatar_url"])
        self.assertContains(game_page, leaders[0]["avatar_url"])
        self.assertContains(game_page, leaders[2]["avatar_url"])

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

    def _start_and_submit(self, level, elapsed_s, *, pulses=6, laser_hits=0, detector_burns=0, overheats=0, elements_used=0):
        with patch("content.yalda.time.time", return_value=1000.0):
            start = self.client.post(
                "/quantum-yalda/opto-mouse-maze/start/",
                data=json.dumps({"level": level}),
                content_type="application/json",
            )
            self.assertEqual(start.status_code, 200)
            token = start.json()["run_token"]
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
                }),
                content_type="application/json",
            )

    def test_strict_game_rules_speed_attempts_anticheat_and_websocket(self):
        student = make_user("strict_gamer", User.Roles.STUDENT, first_name="امیر", last_name="پارسا")
        other_user = make_user("other_gamer", User.Roles.STUDENT, first_name="سارا", last_name="احمدی")
        self.client.force_login(student)

        page = self.client.get("/quantum-yalda/opto-mouse-maze/")
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "opto-fullscreen-btn")
        self.assertContains(page, "opto-canvas-fullscreen")
        self.assertContains(page, "opto-tools-dock")
        self.assertContains(page, "opto-briefing")
        self.assertContains(page, "opto-board-tabs")
        self.assertContains(page, "hud-heat")
        self.assertContains(page, "data-start-url")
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

        # 5. Optical efficiency & burnout penalties on Level 7 (inv=4)
        _, opt_eff = self._start_and_submit(7, 20.0, pulses=15, elements_used=2)
        _, opt_burn = self._start_and_submit(7, 20.0, pulses=15, detector_burns=2, elements_used=4)
        self.assertGreater(opt_eff.json()["breakdown"]["opt_bonus"], opt_burn.json()["breakdown"]["opt_bonus"])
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

        self.client.force_login(champ)
        with patch("content.yalda.time.time", return_value=1000.0):
            s1 = self.client.post("/quantum-yalda/opto-mouse-maze/start/", data='{"level":7}', content_type="application/json")
            self.assertEqual(s1.status_code, 200)
            s1_json = s1.json()
            self.assertIn("variant", s1_json)
            self.assertIn("power", s1_json["variant"])
            tok_c = s1_json["run_token"]

        sample_replay = {
            "frames": [{"t": 0.0, "x": 1.5, "y": 1.5, "a": 0.0}, {"t": 12.0, "x": 14.5, "y": 8.5, "a": 0.0}],
            "optics": [{"t": 1.5, "placed": [{"cx": 4, "cy": 3, "kind": "nd_03", "angle": 0}, {"cx": 9, "cy": 3, "kind": "mirror", "angle": 135}]}],
        }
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
                    "elements_used": 2,
                    "first_shot_sniper": True,
                    "took_risk_path": True,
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
        self.assertEqual(len(uj["replay_data"]["frames"]), 2)
        self.assertEqual(uj["replay_data"]["optics"][0]["placed"][0]["kind"], "nd_03")

        # Stage-specific standings page shows Level 7 champions cleanly
        st7 = self.client.get("/quantum-yalda/opto-mouse-maze/standings/?level=7")
        self.assertEqual(st7.status_code, 200)
        self.assertContains(st7, "کاوه احمدی")
