"""Comprehensive UX, navigation, and role-isolation checks across all admin panels."""
import re

from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from content.models import ProgramBlock, YaldaSection
from reviews.models import Assignment, Review
from tests.helpers import PASSWORD, make_paper, make_reviewer, make_staff_admin, make_student, make_user, seed


class UnifiedAdminUxTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        from django.core.management import call_command

        call_command("seed_content", verbosity=0)
        cls.superadmin = User.objects.create_superuser(
            username="ux-root", password=PASSWORD, email="ux-root@example.com"
        )
        cls.reviewer_admin = make_staff_admin("ux-rev-admin", User.Roles.REVIEWER_ADMIN, "reviewer_admins")
        cls.student_admin = make_staff_admin("ux-stu-admin", User.Roles.STUDENT_ADMIN, "student_admins")
        cls.creator_admin = make_staff_admin("ux-cre-admin", User.Roles.CREATOR_ADMIN, "creator_admins")
        cls.support_agent = make_user("ux-agent", User.Roles.SUPPORT_AGENT)
        cls.student = make_student("ux-student", first_name="نگار", last_name="احمدی")
        cls.prof = make_user("ux-prof", User.Roles.PROFESSOR, first_name="دکتر", last_name="امینی")
        cls.reviewer = make_reviewer("ux-rev", first_name="دکتر", last_name="رضایی")
        cls.paper = make_paper("UX-01")
        cls.assignment = Assignment.objects.create(reviewer=cls.reviewer, paper=cls.paper)
        Review.objects.create(assignment=cls.assignment, status=Review.Status.DRAFT)

    def _assert_clean_admin_chrome(self, response, expected_namespace, *, is_superuser=False, is_index=False):
        self.assertEqual(response.status_code, 200, f"Unexpected status {response.status_code}")
        html = response.content.decode()
        self.assertIn("css/admin_panel.css", html)
        self.assertIn("adm-subnav-wrap", html)
        self.assertIn('href="/">بازگشت به صفحه اصلی</a>', html)
        # Duplicate raw Django sidebar and duplicate "View site" must be absent
        self.assertNotIn("id=\"nav-sidebar\"", html)
        self.assertNotIn("نمایش وبگاه", html)
        # No legacy or developer-only strings exposed to admins
        self.assertNotIn("شطرنج نوری", html)
        self.assertNotIn("reviews.services.rank_value", html)
        if is_superuser:
            self.assertIn("adm-superbar", html)
        else:
            self.assertNotIn("adm-superbar", html)
        if is_index:
            self.assertIn("adm-hub", html)
            self.assertIn("adm-kpis", html)
            self.assertIn("adm-groups", html)
        else:
            self.assertIn('class="breadcrumbs"', html)

    def test_reviewer_admin_pages_are_unified_and_accessible(self):
        self.client.force_login(self.reviewer_admin)
        index = self.client.get(reverse("reviewer_admin:index"))
        self._assert_clean_admin_chrome(index, "reviewer_admin", is_index=True)

        pages = [
            reverse("reviewer_admin:reviews_paper_changelist"),
            reverse("reviewer_admin:reviews_paper_add"),
            reverse("reviewer_admin:reviews_paper_bulk_upload"),
            reverse("reviewer_admin:reviews_reviewsection_changelist"),
            reverse("reviewer_admin:reviews_assignment_changelist"),
            reverse("reviewer_admin:reviews_review_changelist"),
            reverse("reviewer_admin:reviews_review_all_reviews"),
            reverse("reviewer_admin:reviews_review_results"),
            reverse("reviewer_admin:reviews_criterion_changelist"),
            reverse("reviewer_admin:professor_access"),
            reverse("reviewer_admin:accounts_user_changelist"),
            reverse("reviewer_admin:content_reviewerbankentry_changelist"),
            reverse("reviewer_admin:audit_auditlog_changelist"),
        ]
        for url in pages:
            with self.subTest(url=url):
                self._assert_clean_admin_chrome(self.client.get(url), "reviewer_admin")

        # Role dashboard uses unified hub layout
        dash = self.client.get(reverse("reviewer:dashboard"))
        self.assertEqual(dash.status_code, 200)
        self.assertContains(dash, "adm-hub")
        self.assertContains(dash, "adm-groups")

    def test_student_admin_pages_are_unified_and_accessible(self):
        self.client.force_login(self.student_admin)
        index = self.client.get(reverse("student_admin:index"))
        self._assert_clean_admin_chrome(index, "student_admin", is_index=True)

        pages = [
            reverse("student_admin:participants"),
            reverse("student_admin:professors"),
            reverse("student_admin:professor_add"),
            reverse("student_admin:professor_detail", args=[self.prof.pk]),
            reverse("student_admin:professor_detail", args=[self.reviewer.pk]),
            reverse("student_admin:competitions"),
            reverse("student_admin:registration"),
            reverse("student_admin:support_agents"),
            reverse("student_admin:support_ticket_changelist"),
            reverse("student_admin:content_yaldasignup_changelist"),
            reverse("student_admin:content_reviewerbankentry_changelist"),
            reverse("student_admin:accounts_user_changelist"),
            reverse("student_admin:audit_auditlog_changelist"),
        ]
        for url in pages:
            with self.subTest(url=url):
                self._assert_clean_admin_chrome(self.client.get(url), "student_admin")

        # Student-admin dashboard shares the organized overview
        dash = self.client.get(reverse("student:dashboard"))
        self.assertEqual(dash.status_code, 200)
        self.assertContains(dash, "adm-hub")
        self.assertContains(dash, "adm-groups")

        # Superadmin-only tools remain forbidden to student_admin
        self.assertEqual(self.client.get(reverse("student_admin:release_phone")).status_code, 403)
        self.assertEqual(self.client.get(reverse("student_admin:server_status")).status_code, 403)

    def test_creator_admin_pages_are_unified_and_accessible(self):
        self.client.force_login(self.creator_admin)
        index = self.client.get(reverse("creator_admin:index"))
        self._assert_clean_admin_chrome(index, "creator_admin", is_index=True)
        self.assertContains(index, 'id="photo-notification-link"')
        self.assertContains(index, "photo_review_alerts.js")

        pages = [
            reverse("creator_admin:photo_review"),
            reverse("creator_admin:accounts_avatarreview_changelist"),
            reverse("creator_admin:content_yaldaentry_changelist"),
            reverse("creator_admin:content_sitepopup_changelist"),
            reverse("creator_admin:content_textgroup_changelist"),
            reverse("creator_admin:content_page_changelist"),
            reverse("creator_admin:content_topic_changelist"),
            reverse("creator_admin:content_importantdate_changelist"),
            reverse("creator_admin:content_sitefile_changelist"),
            reverse("creator_admin:content_programblock_changelist"),
            reverse("creator_admin:content_dayprogramitem_changelist"),
            reverse("creator_admin:content_scientificcommitteemember_changelist"),
            reverse("creator_admin:content_yaldasection_changelist"),
            reverse("creator_admin:content_yaldafield_changelist"),
            reverse("creator_admin:content_reviewerbankfield_changelist"),
            reverse("creator_admin:opto_maze_reset"),
            reverse("creator_admin:audit_auditlog_changelist"),
        ]
        for url in pages:
            with self.subTest(url=url):
                self._assert_clean_admin_chrome(self.client.get(url), "creator_admin")

        # Singleton settings models redirect cleanly to their edit forms
        for singleton_name in (
            "creator_admin:content_sitesettings_changelist",
            "creator_admin:content_chatwidgetsettings_changelist",
        ):
            with self.subTest(singleton=singleton_name):
                self._assert_clean_admin_chrome(
                    self.client.get(reverse(singleton_name), follow=True),
                    "creator_admin",
                )

        # Dashboard uses unified hub layout
        dash = self.client.get(reverse("creator:dashboard"))
        self.assertEqual(dash.status_code, 200)
        self.assertContains(dash, "adm-hub")
        self.assertContains(dash, "adm-groups")

        # Superadmin-only opto solutions remain forbidden
        self.assertEqual(self.client.get(reverse("creator_admin:opto_maze_solutions")).status_code, 403)

    def test_superadmin_crawls_every_admin_link_without_error_or_clutter(self):
        self.client.force_login(self.superadmin)
        start_urls = [
            reverse("reviewer_admin:index"),
            reverse("student_admin:index"),
            reverse("creator_admin:index"),
        ]
        seen = set()
        for url in start_urls:
            resp = self.client.get(url)
            self._assert_clean_admin_chrome(resp, "", is_superuser=True, is_index=True)
            # Raw Django model drawer exists inside <details> for superadmin
            self.assertContains(resp, "adm-raw-models")
            for href in re.findall(r'href="(/[^"#]*)"', resp.content.decode()):
                if href.startswith(("/_static/", "/assets/")) or "export=" in href or href in ("/",):
                    continue
                if href in seen:
                    continue
                seen.add(href)
                sub = self.client.get(href)
                self.assertIn(sub.status_code, (200, 302), f"Broken admin link {href} -> {sub.status_code}")

        # Verify superadmin-only special pages render cleanly
        for url in (
            reverse("student_admin:release_phone"),
            reverse("student_admin:server_status"),
            reverse("student_admin:support_chatroom_changelist"),
            reverse("student_admin:support_chatmessage_changelist"),
            reverse("creator_admin:accounts_user_changelist"),
            reverse("creator_admin:opto_maze_solutions"),
        ):
            with self.subTest(super_url=url):
                resp = self.client.get(url)
                self._assert_clean_admin_chrome(resp, "", is_superuser=True)

        # Login page must NOT show authenticated admin subnav
        self.client.logout()
        login_page = self.client.get(reverse("student_admin:login"))
        self.assertEqual(login_page.status_code, 200)
        self.assertNotIn("adm-subnav-wrap", login_page.content.decode())

    def test_support_agent_panel_renders_cleanly_and_stays_isolated(self):
        self.client.force_login(self.support_agent)
        panel = self.client.get(reverse("support:panel"))
        self.assertEqual(panel.status_code, 200)
        self.assertContains(panel, 'id="agent-ticket"')
        self.assertContains(panel, 'id="agent-chat"')
        for forbidden in ("/student/admin/", "/reviewer/admin/", "/creator/admin/"):
            self.assertNotEqual(self.client.get(forbidden).status_code, 200)
