"""Tests for the superadmin-only unified admins & reviewers management section."""
from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from audit.models import AuditLog
from reviews.models import Assignment, Review
from tests.helpers import PASSWORD, assign, make_paper, make_reviewer, make_staff_admin, make_student, make_user, seed, without_interactive_challenge


@without_interactive_challenge
class ManageAdminsAndReviewersTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.superuser = User.objects.create_superuser("ma_root", "root@example.com", PASSWORD)
        cls.creator = make_staff_admin("ma_creator", User.Roles.CREATOR_ADMIN, "creator_admins")
        cls.photo_mod = make_staff_admin("ma_photomod", User.Roles.PHOTO_MODERATOR, "photo_moderators")
        cls.student_admin = make_staff_admin("ma_stuadm", User.Roles.STUDENT_ADMIN, "student_admins")
        cls.reviewer_admin = make_staff_admin("ma_revadm", User.Roles.REVIEWER_ADMIN, "reviewer_admins")
        cls.support_agent = make_user("ma_agent", User.Roles.SUPPORT_AGENT)
        cls.reviewer = make_reviewer("ma_rev", first_name="دکتر", last_name="رضایی", review_field="لیزر")
        cls.student = make_student("ma_plain_stu")
        cls.professor = make_user("ma_plain_prof", User.Roles.PROFESSOR)

    def test_non_superusers_cannot_access_any_manage_admins_endpoint(self):
        urls = [
            reverse("creator_admin:manage_admins"),
            reverse("student_admin:manage_admins"),
            reverse("reviewer_admin:manage_admins"),
            reverse("creator_admin:manage_admins_add"),
            reverse("creator_admin:manage_admins_edit", args=[self.reviewer.pk]),
            reverse("creator_admin:manage_admins_delete", args=[self.reviewer.pk]),
        ]
        # Anonymous redirected
        for u in urls:
            self.assertEqual(self.client.get(u).status_code, 302)
        for actor in (
            self.creator,
            self.photo_mod,
            self.student_admin,
            self.reviewer_admin,
            self.support_agent,
            self.reviewer,
            self.student,
        ):
            self.client.force_login(actor)
            for u in urls:
                res = self.client.get(u)
                self.assertIn(res.status_code, (302, 403), f"{actor.username} reached {u} ({res.status_code})")

        # Superbar link hidden from non-superusers
        self.client.force_login(self.creator)
        idx = self.client.get(reverse("creator_admin:index"))
        self.assertNotContains(idx, reverse("creator_admin:manage_admins"))

    def test_list_shows_all_admins_and_reviewers_excludes_plain_participants(self):
        self.client.force_login(self.superuser)
        res = self.client.get(reverse("creator_admin:manage_admins"))
        self.assertEqual(res.status_code, 200)
        self.assertIn("no-store", res["Cache-Control"])
        self.assertContains(res, reverse("creator_admin:manage_admins"))

        for expected in (
            self.superuser.username,
            self.creator.username,
            self.photo_mod.username,
            self.student_admin.username,
            self.reviewer_admin.username,
            self.support_agent.username,
            self.reviewer.username,
        ):
            self.assertContains(res, expected)
        self.assertNotContains(res, self.student.username)
        self.assertNotContains(res, self.professor.username)

        # Filter by role tab & search by review_field
        rev_tab = self.client.get(reverse("reviewer_admin:manage_admins"), {"role": "reviewer"})
        self.assertContains(rev_tab, self.reviewer.username)
        self.assertNotContains(rev_tab, self.creator.username)

        searched = self.client.get(reverse("student_admin:manage_admins"), {"q": "لیزر"})
        self.assertContains(searched, self.reviewer.username)
        self.assertNotContains(searched, self.creator.username)

    def test_create_edit_and_role_flag_consistency(self):
        self.client.force_login(self.superuser)

        # Create new photo_moderator
        create_res = self.client.post(
            reverse("creator_admin:manage_admins_add"),
            {
                "username": "new_pm_uni",
                "first_name": "الهام",
                "last_name": "نوری",
                "email": "elham@example.com",
                "phone": "",
                "institution": "SBU",
                "review_field": "",
                "role": User.Roles.PHOTO_MODERATOR,
                "is_active": "on",
                "password1": "Str0ng-Uni-Pass!7",
                "password2": "Str0ng-Uni-Pass!7",
            },
        )
        self.assertRedirects(create_res, reverse("creator_admin:manage_admins"), fetch_redirect_response=False)
        created = User.objects.get(username="new_pm_uni")
        self.assertTrue(created.is_staff)
        self.assertFalse(created.is_superuser)
        self.assertTrue(created.groups.filter(name="photo_moderators").exists())

        # Promote existing reviewer to creator_admin via edit -> preserves participant_role & syncs groups
        edit_res = self.client.post(
            reverse("creator_admin:manage_admins_edit", args=[self.reviewer.pk]),
            {
                "username": self.reviewer.username,
                "first_name": "دکتر",
                "last_name": "رضایی‌مقدم",
                "email": "rev@example.com",
                "phone": "",
                "institution": "بهشتی",
                "review_field": "فوتونیک",
                "role": User.Roles.CREATOR_ADMIN,
                "is_active": "on",
                "new_password": "",
            },
        )
        self.assertRedirects(edit_res, reverse("creator_admin:manage_admins"), fetch_redirect_response=False)
        self.reviewer.refresh_from_db()
        self.assertEqual(self.reviewer.role, User.Roles.CREATOR_ADMIN)
        self.assertEqual(self.reviewer.participant_role, User.Roles.REVIEWER)
        self.assertTrue(self.reviewer.is_staff)
        self.assertFalse(self.reviewer.is_superuser)
        self.assertTrue(self.reviewer.groups.filter(name="creator_admins").exists())
        self.assertTrue(self.reviewer.check_password(PASSWORD))

        # Editing to support_agent clears is_staff & assigns support_agents group, optional password resets cleanly
        self.client.post(
            reverse("creator_admin:manage_admins_edit", args=[created.pk]),
            {
                "username": created.username,
                "first_name": "الهام",
                "last_name": "نوری",
                "email": "elham@example.com",
                "phone": "",
                "institution": "SBU",
                "review_field": "",
                "role": User.Roles.SUPPORT_AGENT,
                "is_active": "on",
                "new_password": "An0ther-Str0ng-Pass!9",
            },
        )
        created.refresh_from_db()
        self.assertFalse(created.is_staff)
        self.assertTrue(created.groups.filter(name="support_agents").exists())
        self.assertTrue(created.check_password("An0ther-Str0ng-Pass!9"))

    def test_guards_and_hard_delete_from_database_with_audit_log(self):
        self.client.force_login(self.superuser)

        # Cannot demote or deactivate the last active superuser
        demote = self.client.post(
            reverse("creator_admin:manage_admins_edit", args=[self.superuser.pk]),
            {
                "username": self.superuser.username,
                "first_name": "",
                "last_name": "",
                "email": "root@example.com",
                "phone": "",
                "institution": "",
                "review_field": "",
                "role": User.Roles.STUDENT,
                "is_active": "",
            },
        )
        self.assertEqual(demote.status_code, 200)
        self.superuser.refresh_from_db()
        self.assertTrue(self.superuser.is_superuser)
        self.assertTrue(self.superuser.is_active)

        # Cannot delete self
        self_del = self.client.post(
            reverse("creator_admin:manage_admins_delete", args=[self.superuser.pk]),
            {"confirm": "on"},
        )
        self.assertRedirects(self_del, reverse("creator_admin:manage_admins"), fetch_redirect_response=False)
        self.assertTrue(User.objects.filter(pk=self.superuser.pk).exists())

        # Create related assignment/review for reviewer and verify impact preview + confirm requirement
        paper = make_paper("MA-01")
        asgn = assign(self.reviewer, paper)
        Review.objects.create(assignment=asgn)

        del_page = self.client.get(reverse("creator_admin:manage_admins_delete", args=[self.reviewer.pk]))
        self.assertEqual(del_page.status_code, 200)
        self.assertContains(del_page, "تخصیص‌های داوری")
        self.assertContains(del_page, "فرم‌های داوری")

        # Without confirm checkbox, row remains
        no_confirm = self.client.post(reverse("creator_admin:manage_admins_delete", args=[self.reviewer.pk]), {})
        self.assertRedirects(
            no_confirm,
            reverse("creator_admin:manage_admins_delete", args=[self.reviewer.pk]),
            fetch_redirect_response=False,
        )
        self.assertTrue(User.objects.filter(pk=self.reviewer.pk).exists())

        # Confirmed POST hard-deletes from DB and preserves audit log snapshot
        rev_pk = self.reviewer.pk
        rev_name = self.reviewer.username
        confirmed = self.client.post(
            reverse("creator_admin:manage_admins_delete", args=[rev_pk]),
            {"confirm": "on"},
        )
        self.assertRedirects(confirmed, reverse("creator_admin:manage_admins"), fetch_redirect_response=False)
        self.assertFalse(User.objects.filter(pk=rev_pk).exists())
        log = AuditLog.objects.filter(event=AuditLog.Event.ADMIN_DELETE).order_by("-pk").first()
        self.assertIsNotNone(log)
        self.assertEqual(log.details["deleted_username"], rev_name)
        self.assertEqual(log.details["deleted_role"], User.Roles.REVIEWER)
