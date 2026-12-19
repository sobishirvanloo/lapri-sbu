"""Tests for dedicated photo_moderator role and preserving promoted participants."""
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse

from accounts.admin import StudentSiteUserAdmin
from accounts.models import PhotoReviewNotification, User
from accounts.participants import participant_stats, participants
from accounts.photo_notifications import notify_photo_upload
from admin_sites import student_admin_site
from tests.helpers import PASSWORD, make_staff_admin, make_student, make_user, seed, without_interactive_challenge


@without_interactive_challenge
class PhotoModeratorAndPromotedMemberTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.creator = make_staff_admin(
            "creator_pm", User.Roles.CREATOR_ADMIN, "creator_admins",
            first_name="مدیر", last_name="محتوا",
        )
        cls.student_admin = make_staff_admin(
            "student_adm_pm", User.Roles.STUDENT_ADMIN, "student_admins",
            first_name="مدیر", last_name="شرکت‌کنندگان",
        )
        cls.superuser = make_user(
            "root_pm", User.Roles.SUPERADMIN, is_staff=True, is_superuser=True
        )
        cls.photo_mod = make_staff_admin(
            "mod_only", User.Roles.PHOTO_MODERATOR, "photo_moderators",
            first_name="ناظر", last_name="تصویر",
        )
        cls.student = make_student(
            "stu_keep", first_name="سارا", last_name="احمدی",
            email="sara-secret@example.com", phone="09120001122",
        )
        cls.professor = make_user(
            "prof_keep", User.Roles.PROFESSOR,
            first_name="دکتر", last_name="کریمی",
            email="prof-secret@example.com",
        )

    def test_photo_moderator_login_redirects_and_access_is_strictly_scoped(self):
        resp = self.client.post(
            reverse("creator:login"),
            {"username": self.photo_mod.username, "password": PASSWORD},
        )
        self.assertRedirects(resp, reverse("creator_admin:photo_review"), fetch_redirect_response=False)

        # Index redirects straight to photo_review
        idx = self.client.get(reverse("creator_admin:index"))
        self.assertRedirects(idx, reverse("creator_admin:photo_review"), fetch_redirect_response=False)

        # Photo review, avatar review, and contest entry list allowed
        notify_photo_upload(
            uploader=self.student, kind=PhotoReviewNotification.Kind.AVATAR, object_key="u1"
        )
        review_page = self.client.get(reverse("creator_admin:photo_review"))
        self.assertEqual(review_page.status_code, 200)
        # Contact PII is hidden from limited photo moderators
        self.assertNotContains(review_page, "sara-secret@example.com")
        self.assertNotContains(review_page, "09120001122")
        self.assertNotContains(review_page, reverse("creator_admin:photo_moderators"))  # no link to photo_moderators management

        self.assertEqual(
            self.client.get(reverse("creator_admin:accounts_avatarreview_changelist")).status_code, 200
        )
        yalda_page = self.client.get(reverse("creator_admin:content_yaldaentry_changelist"))
        self.assertEqual(yalda_page.status_code, 200)
        self.assertNotContains(yalda_page, 'value="export_csv"')
        self.assertNotContains(yalda_page, 'value="export_pdf"')
        self.assertNotContains(yalda_page, 'value="vote_adjustment"')
        self.assertNotContains(yalda_page, 'name="vote_count"')

        # Full creator_admin & superadmin endpoints are denied
        for forbidden_url in (
            reverse("creator:dashboard"),
            reverse("creator_admin:photo_moderators"),
            reverse("creator_admin:opto_maze_reset"),
            reverse("creator_admin:opto_maze_solutions"),
            reverse("creator_admin:content_sitesettings_changelist"),
            reverse("creator_admin:content_page_changelist"),
            reverse("creator_admin:audit_auditlog_changelist"),
            reverse("creator_admin:accounts_user_changelist"),
            reverse("support:panel"),
        ):
            res = self.client.get(forbidden_url)
            self.assertIn(res.status_code, (302, 403), f"{forbidden_url} returned {res.status_code}")

        # Also check creator_admin sees contact info on photo_review
        self.client.force_login(self.creator)
        notify_photo_upload(
            uploader=self.student, kind=PhotoReviewNotification.Kind.AVATAR, object_key="u2"
        )
        creator_review = self.client.get(reverse("creator_admin:photo_review"))
        self.assertContains(creator_review, "sara-secret@example.com")

    def test_creator_can_create_promote_and_revoke_photo_moderators(self):
        self.client.force_login(self.creator)

        # 1) Create standalone photo moderator
        create_resp = self.client.post(
            reverse("creator_admin:photo_moderators"),
            {
                "operation": "create",
                "username": "standalone_pm",
                "first_name": "زهرا",
                "last_name": "راد",
                "email": "zahra@example.com",
                "password1": "Str0ng-Mod-Pass!99",
                "password2": "Str0ng-Mod-Pass!99",
            },
        )
        self.assertRedirects(create_resp, reverse("creator_admin:photo_moderators"), fetch_redirect_response=False)
        standalone = User.objects.get(username="standalone_pm")
        self.assertEqual(standalone.role, User.Roles.PHOTO_MODERATOR)
        self.assertEqual(standalone.participant_role, "")
        self.assertTrue(standalone.is_staff)
        self.assertFalse(standalone.is_superuser)
        self.assertTrue(standalone.groups.filter(name="photo_moderators").exists())

        # 2) Promote existing registered student
        promote_resp = self.client.post(
            reverse("creator_admin:photo_moderators"),
            {"operation": "promote", "user_id": self.student.pk},
        )
        self.assertRedirects(promote_resp, reverse("creator_admin:photo_moderators"), fetch_redirect_response=False)
        self.student.refresh_from_db()
        self.assertEqual(self.student.role, User.Roles.PHOTO_MODERATOR)
        self.assertEqual(self.student.participant_role, User.Roles.STUDENT)
        self.assertTrue(self.student.is_staff)
        self.assertTrue(self.student.groups.filter(name="photo_moderators").exists())

        # 3) Revoke promoted student -> restored to student & non-staff
        revoke_stu = self.client.post(
            reverse("creator_admin:photo_moderators"),
            {"operation": "revoke", "user_id": self.student.pk},
        )
        self.assertRedirects(revoke_stu, reverse("creator_admin:photo_moderators"), fetch_redirect_response=False)
        self.student.refresh_from_db()
        self.assertEqual(self.student.role, User.Roles.STUDENT)
        self.assertFalse(self.student.is_staff)
        self.assertFalse(self.student.groups.filter(name="photo_moderators").exists())

        # 4) Revoke standalone -> deactivated
        revoke_sa = self.client.post(
            reverse("creator_admin:photo_moderators"),
            {"operation": "revoke", "user_id": standalone.pk},
        )
        self.assertRedirects(revoke_sa, reverse("creator_admin:photo_moderators"), fetch_redirect_response=False)
        standalone.refresh_from_db()
        self.assertFalse(standalone.is_active)
        self.assertFalse(standalone.is_staff)

    def test_promoted_members_stay_in_participant_lists_and_are_readonly_for_student_admin(self):
        # Promote professor to photo_moderator via creator panel
        self.client.force_login(self.creator)
        self.client.post(
            reverse("creator_admin:photo_moderators"),
            {"operation": "promote", "user_id": self.professor.pk},
        )
        # Promote student to support_agent via real superuser assign_existing endpoint
        self.client.force_login(self.superuser)
        assign_resp = self.client.post(
            reverse("creator_admin:assign_existing"),
            {
                "user_id": self.student.pk,
                "source_role": self.student.role,
                "role": User.Roles.SUPPORT_AGENT,
                "confirm": "on",
            },
        )
        self.assertRedirects(assign_resp, reverse("creator_admin:assign_existing"), fetch_redirect_response=False)

        self.professor.refresh_from_db()
        self.student.refresh_from_db()
        self.assertEqual(self.professor.participant_role, User.Roles.PROFESSOR)
        self.assertEqual(self.student.participant_role, User.Roles.STUDENT)

        # Standalone photo_mod (participant_role="") must NOT appear in participants()
        ids = set(participants().values_list("pk", flat=True))
        self.assertIn(self.professor.pk, ids)
        self.assertIn(self.student.pk, ids)
        self.assertNotIn(self.photo_mod.pk, ids)

        class _Req:
            user = self.student_admin

        stats = participant_stats(_Req())
        self.assertGreaterEqual(stats["students"], 1)
        self.assertGreaterEqual(stats["faculty"], 1)

        # Student admin sees both in directory & professor in professors list
        self.client.force_login(self.student_admin)
        directory = self.client.get(reverse("student_admin:participants"))
        self.assertEqual(directory.status_code, 200)
        self.assertContains(directory, self.student.username)
        self.assertContains(directory, self.professor.username)
        self.assertContains(directory, "فقط مشاهده")

        profs_page = self.client.get(reverse("student_admin:professors"))
        self.assertEqual(profs_page.status_code, 200)
        self.assertContains(profs_page, self.professor.username)

        # Non-superuser student_admin cannot edit promoted professor via /student/admin/professors/
        edit_resp = self.client.post(
            reverse("student_admin:professor_detail", args=[self.professor.pk]),
            {"username": self.professor.username, "first_name": "هک", "last_name": "شد", "is_active": "on"},
        )
        self.assertEqual(edit_resp.status_code, 403)
        self.professor.refresh_from_db()
        self.assertEqual(self.professor.first_name, "دکتر")

        # StudentSiteUserAdmin keeps promoted members visible yet read-only
        ma = StudentSiteUserAdmin(User, student_admin_site)
        class _Req:
            user = self.student_admin
        self.assertIn(self.professor.pk, set(ma.get_queryset(_Req()).values_list("pk", flat=True)))
        self.assertFalse(ma.has_change_permission(_Req(), self.professor))
        self.assertFalse(ma.has_delete_permission(_Req(), self.professor))
        self.assertFalse(ma.has_change_permission(_Req(), self.student))

    def test_promoted_participants_can_still_login_and_use_their_original_portal(self):
        from accounts.forms import ProfessorPasswordResetForm, ReviewerPasswordResetForm, StudentPasswordResetForm
        from content.yalda import _participant

        # Standalone photo_moderator MUST remain rejected on participant logins and Yalda
        for login_url in ("student:login", "professor:login", "reviewer:login"):
            bad = self.client.post(
                reverse(login_url),
                {"username": self.photo_mod.username, "password": PASSWORD},
            )
            self.assertEqual(bad.status_code, 200)
            self.assertNotIn("_auth_user_id", self.client.session)
        self.assertFalse(_participant(self.photo_mod))

        # Promote student -> photo_moderator, professor -> support_agent, reviewer -> creator_admin
        reviewer = make_user(
            "rev_keep_login", User.Roles.REVIEWER,
            first_name="داور", last_name="نمونه", email="rev-keep@example.com",
        )
        self.client.force_login(self.superuser)
        for person, new_role in (
            (self.student, User.Roles.PHOTO_MODERATOR),
            (self.professor, User.Roles.SUPPORT_AGENT),
            (reviewer, User.Roles.CREATOR_ADMIN),
        ):
            self.client.post(
                reverse("creator_admin:assign_existing"),
                {
                    "user_id": person.pk,
                    "source_role": person.role,
                    "role": new_role,
                    "confirm": "on",
                },
            )
        self.student.refresh_from_db()
        self.professor.refresh_from_db()
        reviewer.refresh_from_db()

        # Student promoted to photo_moderator can still log into /student/login/ and access /student/ + Yalda
        self.client.logout()
        s_login = self.client.post(
            reverse("student:login"), {"username": self.student.username, "password": PASSWORD}
        )
        self.assertRedirects(s_login, reverse("student:dashboard"), fetch_redirect_response=False)
        self.assertEqual(self.client.get(reverse("student:dashboard")).status_code, 200)
        self.assertTrue(_participant(self.student))
        # Password reset allows promoted student on /student/
        self.assertIn(self.student, list(StudentPasswordResetForm().get_users(self.student.email)))
        # Still cannot reach professor/reviewer portals or creator dashboard
        self.assertEqual(self.client.get(reverse("professor:dashboard")).status_code, 403)
        self.assertEqual(self.client.get(reverse("creator:dashboard")).status_code, 403)

        # Professor promoted to support_agent can still log into /professor/login/ and access /professor/ + Yalda
        self.client.logout()
        p_login = self.client.post(
            reverse("professor:login"), {"username": self.professor.username, "password": PASSWORD}
        )
        self.assertRedirects(p_login, reverse("professor:dashboard"), fetch_redirect_response=False)
        self.assertEqual(self.client.get(reverse("professor:dashboard")).status_code, 200)
        self.assertTrue(_participant(self.professor))
        self.assertIn(self.professor, list(ProfessorPasswordResetForm().get_users(self.professor.email)))
        self.assertEqual(self.client.get(reverse("student:dashboard")).status_code, 403)

        # Reviewer promoted to creator_admin can still log into /reviewer/login/ AND /professor/login/
        self.client.logout()
        r_login = self.client.post(
            reverse("reviewer:login"), {"username": reviewer.username, "password": PASSWORD}
        )
        self.assertRedirects(r_login, reverse("reviewer:dashboard"), fetch_redirect_response=False)
        self.assertEqual(self.client.get(reverse("reviewer:dashboard")).status_code, 200)
        self.assertEqual(self.client.get(reverse("professor:dashboard")).status_code, 200)
        self.assertTrue(_participant(reviewer))
        self.assertIn(reviewer, list(ReviewerPasswordResetForm().get_users(reviewer.email)))
