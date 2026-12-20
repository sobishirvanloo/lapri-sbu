"""Tests for the Student Admin unified 3-competition participants panel & CSV/PDF exports."""
import csv
from io import BytesIO, StringIO
from pathlib import Path

from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from accounts.models import User
from audit.models import AuditLog
from content.models import YaldaSection
from content.yalda_models import OptoMazeAttempt, OptoMazeScore, YaldaEntry, YaldaSignup, YaldaVote
from tests.helpers import make_reviewer, make_staff_admin, make_student, make_user, seed


def _webp_bytes():
    buf = BytesIO()
    Image.new("RGB", (8, 8), "#0369A1").save(buf, "WEBP")
    return ContentFile(buf.getvalue(), name="work.webp")


class CompetitionParticipantsPanelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.student_admin = make_staff_admin("comp-stu-admin", User.Roles.STUDENT_ADMIN, "student_admins")
        cls.reviewer_admin = make_staff_admin("comp-rev-admin", User.Roles.REVIEWER_ADMIN, "reviewer_admins")
        cls.creator_admin = make_staff_admin("comp-cre-admin", User.Roles.CREATOR_ADMIN, "creator_admins")
        cls.support_agent = make_user("comp-sup", User.Roles.SUPPORT_AGENT)
        cls.superadmin = User.objects.create_superuser(
            username="comp-root", password="Str0ng-Passw0rd!", email="root@example.com"
        )

        # Participants with full profile info
        cls.u_gold_top = make_student(
            "stu-gold-top",
            first_name="الناز",
            last_name="مرادی",
            email="elnaz@sbu.ac.ir",
            phone="09121001001",
            institution="دانشگاه شهید بهشتی",
            bio="پژوهشگر اپتیک غیرخطی",
        )
        cls.u_gold_low = make_user(
            "prof-gold-low",
            User.Roles.PROFESSOR,
            first_name="دکتر کاوه",
            last_name="سعیدی",
            email="kaveh@ut.ac.ir",
            phone="09121001002",
            institution="دانشگاه تهران",
            bio="هیئت علمی فوتونیک",
        )
        cls.u_yalda = make_student(
            "stu-yalda-1",
            first_name="رها",
            last_name="کریمی",
            email="raha@sharif.edu",
            phone="09121001003",
            institution="دانشگاه شریف",
        )
        cls.u_maze_high = make_student(
            "stu-maze-high",
            first_name="کیان",
            last_name="رحیمی",
            email="kian@sbu.ac.ir",
            phone="09121001004",
            institution="دانشگاه بهشتی",
            bio="دانشجوی ارشد لیزر",
        )
        cls.u_maze_low = make_student(
            "stu-maze-low",
            first_name="نیما",
            last_name="صادقی",
            email="nima@iust.ac.ir",
            phone="09121001005",
            institution="علم و صنعت",
        )
        cls.u_maze_signup_only = make_student(
            "stu-maze-only",
            first_name="مریم",
            last_name="نوری",
            email="maryam@aut.ac.ir",
            phone="09121001006",
            institution="امیرکبیر",
        )
        cls.voters = [
            make_student(f"voter-{i}") for i in range(1, 5)
        ] + [make_reviewer("voter-rev")]

        cls.sec_golden = YaldaSection.objects.get(key="golden")
        cls.sec_yalda = YaldaSection.objects.get(key="yalda")

        # Golden photon entries (3 votes vs 1 hidden entry with 1 vote)
        cls.entry_gold_top = YaldaEntry.objects.create(
            user=cls.u_gold_top,
            section=cls.sec_golden,
            title="پراش لیزر هلیم-نئون",
            organization="آزمایشگاه لیزر",
            description="ثبت تداخل نوری دقیق",
            image=_webp_bytes(),
            answers={"extra_1": {"label": "لنز", "kind": "text", "value": "50mm"}},
            is_visible=True,
        )
        cls.entry_gold_low = YaldaEntry.objects.create(
            user=cls.u_gold_low,
            section=cls.sec_golden,
            title="=تست تزریق فرمول",
            organization="تیم فوتون",
            description="اثر پنهان در گالری",
            image=_webp_bytes(),
            is_visible=False,
        )
        for idx, voter in enumerate(cls.voters[:3], 1):
            YaldaVote.objects.create(
                user=voter, section=cls.sec_golden, entry=cls.entry_gold_top, slot=1
            )
        YaldaVote.objects.create(
            user=cls.voters[3], section=cls.sec_golden, entry=cls.entry_gold_low, slot=1
        )

        # Yalda photon entry (2 votes) + shared multi-competition participant (u_gold_top)
        cls.entry_yalda_1 = YaldaEntry.objects.create(
            user=cls.u_yalda,
            section=cls.sec_yalda,
            title="طیف یلدایی پلاسما",
            organization="تیم یلدا",
            image=_webp_bytes(),
            is_visible=True,
        )
        cls.entry_yalda_multi = YaldaEntry.objects.create(
            user=cls.u_gold_top,
            section=cls.sec_yalda,
            title="انار کوانتومی",
            organization="بهشتی",
            image=_webp_bytes(),
            is_visible=True,
        )
        for voter in cls.voters[:2]:
            YaldaVote.objects.create(
                user=voter, section=cls.sec_yalda, entry=cls.entry_yalda_1, slot=1
            )

        # OptoMaze participants (scores + signup)
        OptoMazeScore.objects.create(
            user=cls.u_maze_high,
            total_score=5400,
            max_level=4,
            best_time_ms=19200,
            total_errors=0,
            level_scores={"1": 1200, "2": 1400, "3": 1400, "4": 1400},
            badges=["flawless", "sniper"],
        )
        OptoMazeAttempt.objects.create(
            user=cls.u_maze_high,
            level=1,
            attempt_number=1,
            is_official=True,
            score=1200,
            time_ms=19200,
            pulses=15,
            run_jti="comp-test-jti-1",
        )
        YaldaSignup.objects.create(
            user=cls.u_maze_high,
            name="کیان رحیمی (ثبت‌نامی)",
            university="دانشگاه شهید بهشتی",
            contact="09121001004",
            level="advanced",
            answers={"extra_team": {"label": "گرایش", "kind": "text", "value": "فوتونیک"}},
        )
        OptoMazeScore.objects.create(
            user=cls.u_maze_low,
            total_score=2200,
            max_level=2,
            best_time_ms=25000,
            total_errors=1,
            level_scores={"1": 1100, "2": 1100},
        )
        YaldaSignup.objects.create(
            user=cls.u_maze_signup_only,
            name="مریم نوری",
            university="امیرکبیر",
            contact="maryam@aut.ac.ir",
            level="beginner",
        )

    @classmethod
    def tearDownClass(cls):
        for entry in YaldaEntry.objects.filter(
            pk__in=[
                cls.entry_gold_top.pk,
                cls.entry_gold_low.pk,
                cls.entry_yalda_1.pk,
                cls.entry_yalda_multi.pk,
            ]
        ):
            if entry.image:
                entry.image.delete(save=False)
        super().tearDownClass()

    def test_access_strictly_restricted_to_student_admin_and_superadmin(self):
        for actor in (
            None,
            self.reviewer_admin,
            self.creator_admin,
            self.support_agent,
            self.u_gold_top,
            self.voters[-1],
        ):
            self.client.logout()
            if actor is not None:
                self.client.force_login(actor)
            for params in ({}, {"export": "csv"}, {"export": "pdf"}):
                resp = self.client.get("/student/admin/competitions/", params)
                self.assertNotEqual(resp.status_code, 200)
                self.assertIn(resp.status_code, (302, 403))

        # Student admin without student_admins group cannot enter
        saved_groups = list(self.student_admin.groups.all())
        try:
            self.student_admin.groups.clear()
            self.client.force_login(self.student_admin)
            self.assertNotEqual(self.client.get("/student/admin/competitions/").status_code, 200)
        finally:
            self.student_admin.groups.set(saved_groups)

        # Student admin and superadmin succeed
        for allowed in (self.student_admin, self.superadmin):
            self.client.force_login(allowed)
            resp = self.client.get("/student/admin/competitions/")
            self.assertEqual(resp.status_code, 200)

    def test_overview_and_panel_display_all_three_competitions_with_full_person_info(self):
        self.client.force_login(self.student_admin)
        for dash_url in ("/student/", "/student/admin/"):
            dash = self.client.get(dash_url)
            self.assertContains(dash, "/student/admin/competitions/")
            self.assertContains(dash, "شرکت‌کنندگان هر سه مسابقه")

        resp = self.client.get("/student/admin/competitions/")
        self.assertEqual(resp.status_code, 200)
        body = resp.content.decode()

        # All 3 competition names + full personal fields appear cleanly
        for expected in (
            "جایزه فوتون طلایی",
            "جایزه فوتون یلدایی",
            "هزارتوی اپتوژنتیک",
            "الناز مرادی",
            "stu-gold-top",
            "elnaz@sbu.ac.ir",
            "09121001001",
            "پژوهشگر اپتیک غیرخطی",
        ):
            self.assertIn(expected, body)
        for expected in (
            "دکتر کاوه سعیدی",
            "kaveh@ut.ac.ir",
            "رها کریمی",
            "کیان رحیمی",
            "kian@sbu.ac.ir",
            "مریم نوری",
        ):
            self.assertIn(expected, body)

        # Default unified ordering: highest votes first, then highest scores
        rows = resp.context["page"].object_list
        self.assertEqual(len(rows), 7)  # 2 golden + 2 yalda + 3 maze (merged high signup+score)
        self.assertEqual(rows[0]["username"], "stu-gold-top")
        self.assertEqual(rows[0]["votes"], 3)
        self.assertEqual(rows[1]["username"], "stu-yalda-1")
        self.assertEqual(rows[1]["votes"], 2)
        self.assertEqual(rows[2]["username"], "prof-gold-low")
        self.assertEqual(rows[2]["votes"], 1)
        self.assertEqual(rows[3]["username"], "stu-maze-high")
        self.assertEqual(rows[3]["score"], 5400)
        self.assertEqual(rows[4]["username"], "stu-maze-low")
        self.assertEqual(rows[4]["score"], 2200)

        # Switch primary sort to score_first
        score_resp = self.client.get("/student/admin/competitions/", {"competition": "all", "sort": "score_first"})
        score_rows = score_resp.context["page"].object_list
        self.assertEqual(score_rows[0]["username"], "stu-maze-high")
        self.assertEqual(score_rows[1]["username"], "stu-maze-low")
        self.assertEqual(score_rows[2]["username"], "stu-gold-top")

    def test_individual_competition_tabs_ordering_and_search(self):
        self.client.force_login(self.student_admin)

        golden = self.client.get("/student/admin/competitions/", {"competition": "golden"})
        g_rows = golden.context["page"].object_list
        self.assertEqual([(r["username"], r["votes"]) for r in g_rows], [("stu-gold-top", 3), ("prof-gold-low", 1)])
        self.assertEqual(g_rows[1]["status_label"], "مخفی در گالری")

        yalda = self.client.get("/student/admin/competitions/", {"competition": "yalda"})
        y_rows = yalda.context["page"].object_list
        self.assertEqual([(r["username"], r["votes"]) for r in y_rows], [("stu-yalda-1", 2), ("stu-gold-top", 0)])

        chess = self.client.get("/student/admin/competitions/", {"competition": "chess"})
        c_rows = chess.context["page"].object_list
        self.assertEqual(
            [(r["username"], r["score"]) for r in c_rows],
            [("stu-maze-high", 5400), ("stu-maze-low", 2200), ("stu-maze-only", 0)],
        )
        self.assertEqual(c_rows[0]["signup_level"], "پیشرفته")
        self.assertIn("بدون خطا", c_rows[0]["badges_text"])

        # Search filters across email / phone / name / work title
        searched = self.client.get("/student/admin/competitions/", {"competition": "all", "q": "kian@sbu.ac.ir"})
        s_rows = searched.context["page"].object_list
        self.assertEqual(len(s_rows), 1)
        self.assertEqual(s_rows[0]["username"], "stu-maze-high")

    def test_photographer_is_searchable_and_separate_from_the_uploader(self):
        from accounts.competitions_report import build_competition_export

        name = "مهسا سپهری"
        YaldaEntry.objects.filter(pk=self.entry_gold_top.pk).update(user=self.superadmin, author_name=name)
        self.client.force_login(self.student_admin)
        for competition in ("golden", "all"):
            with self.subTest(competition=competition):
                response = self.client.get("/student/admin/competitions/", {"competition": competition, "q": name})
                self.assertContains(response, f"عکاس: <bdi>{name}</bdi>")
                self.assertContains(response, self.superadmin.username)
                report = response.context["report"]
                self.assertEqual(len(report["rows"]), 1)
                self.assertEqual(report["rows"][0]["email"], self.superadmin.email)
                for fmt in ("csv", "pdf"):
                    _, headers, rows, _, _ = build_competition_export(report, fmt)
                    self.assertEqual(len(headers), len(rows[0]))
                    self.assertIn(name, " ".join(map(str, rows[0])))
                    self.assertIn(self.superadmin.username, rows[0])

    def test_photographer_is_read_only_in_moderation(self):
        entry = self.entry_gold_top
        name = "سهیل نیلی"
        YaldaEntry.objects.filter(pk=entry.pk).update(user=self.superadmin, author_name=name)
        self.client.force_login(self.creator_admin)
        listing = self.client.get(reverse("creator_admin:content_yaldaentry_changelist"), {"q": name})
        self.assertContains(listing, entry.title)
        detail = reverse("creator_admin:content_yaldaentry_change", args=[entry.pk])
        page = self.client.get(detail)
        self.assertContains(page, name)
        self.assertNotContains(page, 'name="author_name"')
        response = self.client.post(detail, {"author_name": "نام دیگر", "author": "نام دیگر",
                                             "moderation_status": "approved", "is_visible": "on", "_save": "1"})
        self.assertEqual(response.status_code, 302)
        entry.refresh_from_db()
        self.assertEqual(entry.display_name, name)

    def test_separate_csv_and_pdf_exports_for_all_and_each_competition(self):
        self.client.force_login(self.student_admin)

        for comp in ("all", "golden", "yalda", "chess"):
            with self.subTest(comp=comp, fmt="csv"):
                csv_resp = self.client.get(
                    "/student/admin/competitions/", {"competition": comp, "export": "csv"}
                )
                self.assertEqual(csv_resp.status_code, 200)
                self.assertIn("text/csv", csv_resp["Content-Type"])
                raw = csv_resp.content.decode("utf-8-sig")
                parsed = list(csv.reader(StringIO(raw)))
                self.assertGreater(len(parsed), 1)
                if comp == "golden":
                    self.assertEqual(len(parsed), 3)  # header + 2 rows
                    self.assertEqual(parsed[1][3], "stu-gold-top")
                    self.assertEqual(parsed[1][4], "elnaz@sbu.ac.ir")
                    self.assertEqual(parsed[1][5], "09121001001")
                    # Formula injection neutralized
                    self.assertEqual(parsed[2][12], "'=تست تزریق فرمول")
                elif comp == "chess":
                    self.assertEqual(len(parsed), 4)  # header + 3 rows
                    self.assertEqual(parsed[1][3], "stu-maze-high")
                    self.assertEqual(parsed[1][11], "5400")
                    self.assertEqual(parsed[1][4], "kian@sbu.ac.ir")

                entry = AuditLog.objects.filter(event=AuditLog.Event.EXPORT, area="student").latest("created_at")
                self.assertEqual(entry.details["format"], "csv")
                self.assertEqual(entry.details["competition"], comp)

            # PDF must also succeed when BASE_DIR lacks conference-root (Docker layout)
            with self.subTest(comp=comp, fmt="pdf"):
                with override_settings(BASE_DIR=Path("/tmp/nonexistent-conference-dir")):
                    pdf_resp = self.client.get(
                        "/student/admin/competitions/", {"competition": comp, "export": "pdf"}
                    )
                self.assertEqual(pdf_resp.status_code, 200)
                self.assertEqual(pdf_resp["Content-Type"], "application/pdf")
                self.assertTrue(pdf_resp.content.startswith(b"%PDF-"))
                entry = AuditLog.objects.filter(event=AuditLog.Event.EXPORT, area="student").latest("created_at")
                self.assertEqual(entry.details["format"], "pdf")
                self.assertEqual(entry.details["competition"], comp)
