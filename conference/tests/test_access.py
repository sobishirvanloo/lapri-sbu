"""Tests 1, 2, 3: role isolation, identical login errors, object-level access."""
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from accounts.forms import GENERIC_LOGIN_ERROR
from audit.models import AuditLog
from tests.helpers import (
    PASSWORD,
    assign,
    make_paper,
    make_reviewer,
    make_staff_admin,
    make_student,
    seed,
)


from tests.helpers import without_interactive_challenge

@without_interactive_challenge
class RoleIsolationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.reviewer = make_reviewer()
        cls.student = make_student()
        cls.paper = make_paper()
        cls.assignment = assign(cls.reviewer, cls.paper)

    def test_anonymous_is_redirected_to_area_login(self):
        response = self.client.get("/reviewer/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/reviewer/login/", response["Location"])

        response = self.client.get("/student/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/student/login/", response["Location"])

    def test_student_cannot_open_reviewer_urls(self):
        self.client.force_login(self.student)
        for url in (
            "/reviewer/",
            "/reviewer/oral/",
            f"/reviewer/oral/{self.assignment.pk}/",
            "/reviewer/poster/",
            "/reviewer/password/change/",
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)

    def test_reviewer_cannot_open_student_urls(self):
        self.client.force_login(self.reviewer)
        for url in ("/student/", "/student/lunch/", "/student/dorm/", "/student/password/change/"):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)

    def test_wrong_role_login_shows_same_generic_error(self):
        # Correct reviewer password on the student login page.
        wrong_role = self.client.post(
            "/student/login/",
            {"username": self.reviewer.username, "password": PASSWORD},
        )
        # Genuinely wrong password on the same page.
        wrong_password = self.client.post(
            "/student/login/",
            {"username": self.reviewer.username, "password": "definitely-wrong"},
        )
        self.assertEqual(wrong_role.status_code, 200)
        self.assertEqual(wrong_password.status_code, 200)
        self.assertContains(wrong_role, GENERIC_LOGIN_ERROR)
        self.assertContains(wrong_password, GENERIC_LOGIN_ERROR)

        # And the reverse direction.
        reverse_role = self.client.post(
            "/reviewer/login/",
            {"username": self.student.username, "password": PASSWORD},
        )
        self.assertContains(reverse_role, GENERIC_LOGIN_ERROR)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_login_returns_to_requested_area_page_and_ignores_foreign_targets(self):
        for target, expected in (
            ("/reviewer/oral/", "/reviewer/oral/"),
            ("https://elsewhere.test/", "/reviewer/"),
            ("/student/", "/reviewer/"),
        ):
            with self.subTest(target=target):
                self.client.logout()
                response = self.client.post(
                    "/reviewer/login/",
                    {"username": self.reviewer.username, "password": PASSWORD, "next": target},
                )
                self.assertRedirects(response, expected, fetch_redirect_response=False)

    def test_successful_role_login_redirects_to_dashboard(self):
        response = self.client.post(
            "/reviewer/login/",
            {"username": self.reviewer.username, "password": PASSWORD},
            follow=False,
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("reviewer:dashboard"))


class ObjectLevelAccessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.reviewer = make_reviewer("owner")
        cls.other = make_reviewer("intruder")
        cls.paper = make_paper()
        cls.assignment = assign(cls.reviewer, cls.paper)
        cls.other_assignment = assign(cls.other, make_paper("PO-02", kind="poster"))

    def test_reviewer_can_open_own_assignment(self):
        self.client.force_login(self.reviewer)
        response = self.client.get(f"/reviewer/oral/{self.assignment.pk}/")
        self.assertEqual(response.status_code, 200)

    def test_other_reviewers_assignment_is_404(self):
        self.client.force_login(self.other)
        response = self.client.get(f"/reviewer/oral/{self.assignment.pk}/")
        self.assertEqual(response.status_code, 404)

    def test_poster_assignment_is_404_on_oral_url(self):
        self.client.force_login(self.other)
        response = self.client.get(f"/reviewer/oral/{self.other_assignment.pk}/")
        self.assertEqual(response.status_code, 404)


class PasswordResetAreaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.reviewer = make_reviewer(email="reviewer@example.com")
        cls.student = make_student(email="student@example.com")

    def test_each_area_sends_its_own_reset_link(self):
        from django.core import mail

        self.client.post("/reviewer/password/reset/", {"email": "reviewer@example.com"})
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("/reviewer/password/reset/", mail.outbox[0].body)
        self.assertNotIn("/student/password/reset/", mail.outbox[0].body)

        mail.outbox.clear()
        self.client.post("/student/password/reset/", {"email": "student@example.com"})
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("/student/password/reset/", mail.outbox[0].body)
        self.assertNotIn("/reviewer/password/reset/", mail.outbox[0].body)


@without_interactive_challenge
class LockoutTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.reviewer = make_reviewer("locked")

    def test_five_failures_lock_the_username_and_ip(self):
        import gc

        gc.collect()
        for _ in range(5):
            self.client.post(
                "/reviewer/login/",
                {"username": self.reviewer.username, "password": "wrong"},
            )

        response = self.client.post(
            "/reviewer/login/",
            {"username": self.reviewer.username, "password": PASSWORD},
        )
        self.assertEqual(response.status_code, 429)
        self.assertTrue(AuditLog.objects.filter(event=AuditLog.Event.LOCKOUT).exists())
        self.assertContains(response, "ورود موقتاً مسدود است", status_code=429)
        self.assertNotIn("_auth_user_id", self.client.session)


@without_interactive_challenge
class AdminAreaAccessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.reviewer_admin = make_staff_admin(
            "rev-admin", User.Roles.REVIEWER_ADMIN, "reviewer_admins"
        )
        cls.student_admin = make_staff_admin(
            "stu-admin", User.Roles.STUDENT_ADMIN, "student_admins"
        )
        cls.superadmin = User.objects.create_superuser(
            username="super", password=PASSWORD, email="super@example.com"
        )
        cls.superadmin.role = User.Roles.SUPERADMIN
        cls.superadmin.save(update_fields=["role"])

    def _login(self, username, area):
        return self.client.post(
            f"/{area}/login/", {"username": username, "password": PASSWORD}
        )

    def test_reviewer_admin_enters_reviewer_panel_and_admin(self):
        response = self._login(self.reviewer_admin.username, "reviewer")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("reviewer:dashboard"))
        self.assertEqual(self.client.get("/reviewer/").status_code, 200)
        self.assertEqual(self.client.get("/reviewer/admin/").status_code, 200)

    def test_reviewer_admin_cannot_enter_student_area(self):
        self._login(self.reviewer_admin.username, "student")
        self.assertNotIn("_auth_user_id", self.client.session)
        self.client.force_login(self.reviewer_admin)
        self.assertEqual(self.client.get("/student/").status_code, 403)
        self.assertNotEqual(self.client.get("/student/admin/").status_code, 200)

    def test_student_admin_enters_student_panel_and_admin(self):
        response = self._login(self.student_admin.username, "student")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("student:dashboard"))
        self.assertEqual(self.client.get("/student/").status_code, 200)
        self.assertEqual(self.client.get("/student/admin/").status_code, 200)

    def test_student_admin_cannot_enter_reviewer_area(self):
        self._login(self.student_admin.username, "reviewer")
        self.assertNotIn("_auth_user_id", self.client.session)
        self.client.force_login(self.student_admin)
        self.assertEqual(self.client.get("/reviewer/").status_code, 403)
        self.assertNotEqual(self.client.get("/reviewer/admin/").status_code, 200)

    def test_superadmin_can_log_into_every_area(self):
        for area, dashboard in (
            ("reviewer", "/reviewer/"),
            ("student", "/student/"),
        ):
            with self.subTest(area=area):
                self.client.logout()
                response = self._login(self.superadmin.username, area)
                self.assertEqual(response.status_code, 302)
                self.assertEqual(self.client.get(dashboard).status_code, 200)
        self.client.force_login(self.superadmin)
        for url in (
            "/reviewer/admin/",
            "/student/admin/",
            "/reviewer/",
            "/student/",
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_reviewer_admin_panel_has_no_survey_add_form(self):
        self.client.force_login(self.reviewer_admin)
        self.assertEqual(
            self.client.get("/reviewer/admin/reviews/review/add/").status_code, 403
        )


class AreaPasswordResetScopeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.reviewer = make_reviewer("reset-rev", email="reset-rev@example.com")
        cls.student = make_student("reset-stu", email="reset-stu@example.com")

    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend"
    )
    def test_reviewer_page_ignores_student_address(self):
        from django.core import mail as django_mail

        django_mail.outbox.clear()
        self.client.post(
            "/reviewer/password/reset/", {"email": "reset-stu@example.com"}
        )
        self.assertEqual(len(django_mail.outbox), 0)

        self.client.post(
            "/reviewer/password/reset/", {"email": "reset-rev@example.com"}
        )
        self.assertEqual(len(django_mail.outbox), 1)
        self.assertIn("/reviewer/password/reset/", django_mail.outbox[0].body)

    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend"
    )
    def test_student_page_ignores_reviewer_address(self):
        from django.core import mail as django_mail

        django_mail.outbox.clear()
        self.client.post(
            "/student/password/reset/", {"email": "reset-rev@example.com"}
        )
        self.assertEqual(len(django_mail.outbox), 0)

        self.client.post(
            "/student/password/reset/", {"email": "reset-stu@example.com"}
        )
        self.assertEqual(len(django_mail.outbox), 1)
        self.assertIn("/student/password/reset/", django_mail.outbox[0].body)
