"""Test 6 and audit read-only behaviour across the two admin sites."""
from django.test import TestCase

from accounts.models import User
from tests.helpers import (
    assign,
    make_paper,
    make_reviewer,
    make_staff_admin,
    make_student,
    seed,
)


class AdminSiteIsolationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.reviewer_admin = make_staff_admin(
            "r_admin", User.Roles.REVIEWER_ADMIN, "reviewer_admins"
        )
        cls.student_admin = make_staff_admin(
            "s_admin", User.Roles.STUDENT_ADMIN, "student_admins"
        )
        cls.superadmin = User.objects.create_superuser(
            username="root", password="Str0ng-Passw0rd!", email="root@example.com"
        )
        cls.reviewer = make_reviewer()
        cls.student = make_student()
        cls.paper = make_paper()

    def test_default_admin_url_is_gone(self):
        self.assertEqual(self.client.get("/admin/").status_code, 404)

    def test_reviewer_admin_cannot_enter_student_admin(self):
        self.client.force_login(self.reviewer_admin)
        self.assertEqual(self.client.get("/reviewer/admin/").status_code, 200)
        response = self.client.get("/student/admin/")
        self.assertIn(response.status_code, (302, 403))
        self.assertNotEqual(response.status_code, 200)

    def test_student_admin_cannot_enter_reviewer_admin(self):
        self.client.force_login(self.student_admin)
        self.assertEqual(self.client.get("/student/admin/").status_code, 200)
        response = self.client.get("/reviewer/admin/")
        self.assertIn(response.status_code, (302, 403))
        self.assertNotEqual(response.status_code, 200)

    def test_plain_users_get_no_admin_access(self):
        for user in (self.reviewer, self.student):
            self.client.force_login(user)
            for url in ("/reviewer/admin/", "/student/admin/"):
                with self.subTest(user=user.username, url=url):
                    response = self.client.get(url)
                    self.assertIn(response.status_code, (302, 403))

    def test_superadmin_can_use_both_sites(self):
        self.client.force_login(self.superadmin)
        self.assertEqual(self.client.get("/reviewer/admin/").status_code, 200)
        self.assertEqual(self.client.get("/student/admin/").status_code, 200)

    def test_admin_sites_are_area_scoped(self):
        self.client.force_login(self.superadmin)
        # The archived paper model is not exposed in any management site.
        self.assertEqual(
            self.client.get("/reviewer/admin/reviews/paper/").status_code, 404
        )
        self.assertEqual(
            self.client.get("/student/admin/reviews/paper/").status_code, 404
        )

    def test_audit_log_is_read_only(self):
        self.client.force_login(self.superadmin)
        self.assertEqual(
            self.client.get("/creator/admin/audit/auditlog/").status_code, 200
        )
        self.assertEqual(
            self.client.get("/creator/admin/audit/auditlog/add/").status_code, 403
        )


class CreateAdminCommandTests(TestCase):
    def test_creates_role_accounts_with_group_and_staff_flags(self):
        from django.core.management import call_command

        from accounts.models import User

        call_command("setup_groups", verbosity=0)
        call_command(
            "create_admin",
            username="new-radmin",
            role="reviewer_admin",
            password="Str0ng-Passw0rd!",
            verbosity=0,
        )
        user = User.objects.get(username="new-radmin")
        self.assertTrue(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertEqual(user.role, User.Roles.REVIEWER_ADMIN)
        self.assertTrue(user.groups.filter(name="reviewer_admins").exists())
        self.assertTrue(user.check_password("Str0ng-Passw0rd!"))


class SuperadminLogicTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.superadmin = User.objects.create_superuser(
            username="super2", password="Str0ng-Passw0rd!", email="super2@example.com"
        )
        cls.reviewer_admin = make_staff_admin(
            "rev-admin2", User.Roles.REVIEWER_ADMIN, "reviewer_admins"
        )
        cls.reviewer = make_reviewer("plain-rev", email="rev@example.com")
        cls.student = make_student("plain-stu", email="stu@example.com")

    def test_createsuperuser_gets_superadmin_role(self):
        self.assertEqual(self.superadmin.role, User.Roles.SUPERADMIN)
        self.assertTrue(self.superadmin.is_superuser)
        self.assertTrue(self.superadmin.is_staff)

    def test_role_change_syncs_group_after_admin_saves_many_to_many(self):
        from django.urls import reverse

        self.client.force_login(self.superadmin)
        user = self.reviewer_admin
        response = self.client.post(
            reverse("creator_admin:accounts_user_change", args=[user.pk]),
            {"username": user.username, "role": "student_admin", "is_active": "on",
             "groups": list(user.groups.values_list("pk", flat=True)), "_save": "ذخیره"},
        )
        self.assertEqual(response.status_code, 302)
        user.refresh_from_db()
        self.assertEqual(user.role, "student_admin")
        self.assertEqual(list(user.groups.values_list("name", flat=True)), ["student_admins"])
        self.client.force_login(user)
        self.assertEqual(self.client.get("/student/admin/").status_code, 200)

    def test_last_superadmin_cannot_demote_itself(self):
        from django.urls import reverse

        self.client.force_login(self.superadmin)
        response = self.client.post(
            reverse("creator_admin:accounts_user_change", args=[self.superadmin.pk]),
            {
                "username": self.superadmin.username,
                "first_name": "",
                "last_name": "",
                "email": self.superadmin.email,
                "is_active": "on",
                "role": User.Roles.REVIEWER,
                "groups": [],
                "user_permissions": [],
                "_save": "ذخیره",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.superadmin.refresh_from_db()
        self.assertEqual(self.superadmin.role, User.Roles.SUPERADMIN)
        self.assertTrue(self.superadmin.is_superuser)
        self.assertTrue(self.superadmin.is_staff)

    def test_superadmin_sees_system_audit_rows(self):
        from audit.models import AuditLog

        AuditLog.objects.create(
            area="system", event="admin_change", object_repr="SYSTEM-MARKER"
        )
        self.client.force_login(self.superadmin)
        response = self.client.get("/creator/admin/audit/auditlog/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "SYSTEM-MARKER")


class AdminUserCreationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.reviewer_admin = make_staff_admin(
            "creator-rev", User.Roles.REVIEWER_ADMIN, "reviewer_admins"
        )
        cls.superadmin = User.objects.create_superuser(
            username="creator-root",
            password="Str0ng-Passw0rd!",
            email="creator-root@example.com",
        )

    def _post_add(self, url, username, **extra):
        data = {
            "username": username,
            "password1": "Str0ng-Passw0rd!",
            "password2": "Str0ng-Passw0rd!",
            "first_name": "",
            "last_name": "",
            "email": "",
            "is_active": "on",
            "_save": "ذخیره",
        }
        data.update(extra)
        return self.client.post(url, data)

    def test_deactivated_user_session_is_rejected(self):
        self.client.force_login(self.reviewer_admin)
        self.reviewer_admin.is_active = False
        self.reviewer_admin.save(update_fields=["is_active"])
        # The auth backend drops deactivated users from the session, so both
        # the panel and the admin redirect to the login page instead of
        # serving content.
        panel = self.client.get("/reviewer/")
        self.assertEqual(panel.status_code, 404)
        self.assertEqual(self.client.get("/reviewer/admin/").status_code, 302)


class SuperadminSafetyCommandTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()

    def test_cannot_create_the_only_superadmin_as_inactive(self):
        from django.core.management import call_command
        from django.core.management.base import CommandError

        with self.assertRaises(CommandError):
            call_command(
                "create_admin",
                username="inactive-root",
                role="superadmin",
                password="Str0ng-Passw0rd!",
                inactive=True,
                verbosity=0,
            )
        self.assertFalse(User.objects.filter(username="inactive-root").exists())

    def test_cannot_demote_the_only_active_superadmin(self):
        from django.core.management import call_command
        from django.core.management.base import CommandError

        User.objects.create_superuser(
            username="only-root",
            password="Str0ng-Passw0rd!",
            email="only@example.com",
        )
        with self.assertRaises(CommandError):
            call_command(
                "create_admin",
                username="only-root",
                role="reviewer_admin",
                verbosity=0,
            )
        self.assertTrue(User.objects.get(username="only-root").is_superuser)


class StudentParticipantDeletionRegressionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.superadmin = User.objects.create_superuser(
            username="del-root",
            password="Str0ng-Passw0rd!",
            email="del-root@example.com",
        )
        cls.student_admin = make_staff_admin(
            "del-stu-adm", User.Roles.STUDENT_ADMIN, "student_admins"
        )
        cls.student = make_student("del-student")

    def test_superadmin_can_delete_student_with_opto_sessions_and_chat_history(self):
        from django.urls import reverse
        from content.yalda_models import OptoMazeAttempt, OptoMazeRunSession, OptoMazeScore
        from support.models import ChatMessage, ChatRoom, Ticket

        OptoMazeScore.objects.create(user=self.student, total_score=100, max_level=1)
        attempt = OptoMazeAttempt.objects.create(
            user=self.student, level=1, attempt_number=1, score=100, time_ms=1000, run_jti="att-del-1"
        )
        session = OptoMazeRunSession.objects.create(
            user=self.student, level=1, run_jti="run-del-1", started_at=1.0
        )
        # Both __str__ methods must succeed without AttributeError
        self.assertIn("del-student", str(attempt))
        self.assertIn("del-student", str(session))

        room = ChatRoom.objects.create(user=self.student, agent=self.superadmin)
        ChatMessage.objects.create(
            room=room, sender=self.student, sender_name="s", sender_username="del-student", body="hello"
        )
        Ticket.objects.create(user=self.student, subject="subj", message="body")

        del_url = reverse("student_admin:accounts_user_delete", args=[self.student.pk])

        # Non-superuser student_admin still cannot delete users with support history
        self.client.force_login(self.student_admin)
        self.assertEqual(self.client.post(del_url, {"post": "yes"}).status_code, 403)
        self.assertTrue(User.objects.filter(pk=self.student.pk).exists())

        # Superadmin gets a clean 200 confirmation page and 302 deletion
        self.client.force_login(self.superadmin)
        get_resp = self.client.get(del_url)
        self.assertEqual(get_resp.status_code, 200)
        post_resp = self.client.post(del_url, {"post": "yes"})
        self.assertEqual(post_resp.status_code, 302)
        self.assertFalse(User.objects.filter(pk=self.student.pk).exists())

