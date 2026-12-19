"""Participant manager account list and approved-photo access."""
import tempfile
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from tests.helpers import make_staff_admin, make_user, seed


class ParticipantAccountAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.manager = make_staff_admin('account-manager', User.Roles.STUDENT_ADMIN, 'student_admins')
        cls.creator = make_staff_admin('content-manager', User.Roles.CREATOR_ADMIN, 'creator_admins')
        cls.root = make_user('account-root', User.Roles.SUPERADMIN, is_staff=True, is_superuser=True)
        cls.student = make_user('registered-student', User.Roles.STUDENT)
        cls.professor = make_user('registered-professor', User.Roles.PROFESSOR)
        cls.reviewer = make_user('registered-reviewer', User.Roles.REVIEWER)
        User.objects.filter(pk=cls.student.pk).update(date_joined=timezone.now() - timedelta(days=2))
        User.objects.filter(pk=cls.professor.pk).update(date_joined=timezone.now() - timedelta(days=1))

    def test_manager_sees_newest_student_and_professor_not_staff_or_reviewer(self):
        self.client.force_login(self.manager)
        response = self.client.get(reverse('student_admin:accounts_user_changelist'))
        self.assertEqual(response.status_code, 200)
        ids = list(response.context['cl'].result_list.values_list('pk', flat=True))
        self.assertEqual(ids[:2], [self.professor.pk, self.student.pk])
        self.assertNotIn(self.reviewer.pk, ids)
        self.assertNotIn(self.root.pk, ids)
        self.assertContains(response, 'تصویر پروفایل')

    def test_manager_can_edit_professor_without_changing_role_or_staff_flags(self):
        self.client.force_login(self.manager)
        url = reverse('student_admin:accounts_user_change', args=[self.professor.pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        response = self.client.post(url, {
            'username': self.professor.username, 'first_name': 'ستاره', 'last_name': 'آزمایشی',
            'email': '', 'phone': '', 'institution': '', 'review_field': '',
            'is_active': '', 'role': User.Roles.SUPERADMIN, 'is_staff': 'on', 'is_superuser': 'on',
            '_save': '1',
        })
        self.assertEqual(response.status_code, 302)
        self.professor.refresh_from_db()
        self.assertEqual(self.professor.role, User.Roles.PROFESSOR)
        self.assertFalse(self.professor.is_active)
        self.assertFalse(self.professor.is_staff)
        self.assertEqual(self.professor.first_name, 'ستاره')
        from audit.models import AuditLog
        self.assertTrue(AuditLog.objects.filter(event=AuditLog.Event.ADMIN_CHANGE,
                                                 user=self.manager).exists())
        self.assertNotEqual(self.client.get(reverse('student_admin:accounts_user_change', args=[self.root.pk])).status_code, 200)

    def test_manager_can_delete_participant_but_not_reviewer_or_admin(self):
        self.client.force_login(self.manager)
        url = reverse('student_admin:accounts_user_delete', args=[self.professor.pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.post(url, {'post': 'yes'}).status_code, 302)
        self.assertFalse(User.objects.filter(pk=self.professor.pk).exists())
        for person in (self.reviewer, self.root):
            url = reverse('student_admin:accounts_user_delete', args=[person.pk])
            self.assertNotEqual(self.client.get(url).status_code, 200)
            self.assertTrue(User.objects.filter(pk=person.pk).exists())

    def test_admin_photo_is_private_and_approved_only(self):
        with tempfile.TemporaryDirectory() as directory:
            with override_settings(MEDIA_ROOT=directory):
                avatar = Path(directory) / 'avatars' / 'approved.webp'
                avatar.parent.mkdir(parents=True)
                avatar.write_bytes(b'approved')
                User.objects.filter(pk=self.student.pk).update(avatar='avatars/approved.webp')
                url = reverse('student_admin:accounts_user_avatar_preview', args=[self.student.pk])
                self.client.force_login(self.manager)
                self.assertEqual(self.client.get(url).status_code, 200)
                self.client.force_login(self.creator)
                self.assertNotEqual(self.client.get(url).status_code, 200)
                self.client.force_login(self.manager)
                html = self.client.get(reverse('student_admin:accounts_user_changelist')).content.decode()
                self.assertIn(url, html)
                self.assertNotIn('pending-avatar', html)

    def test_superadmin_sees_all_roles_in_newest_first_order(self):
        self.client.force_login(self.root)
        response = self.client.get(reverse('student_admin:accounts_user_changelist'))
        self.assertEqual(response.status_code, 200)
        ids = list(response.context['cl'].result_list.values_list('pk', flat=True))
        self.assertIn(self.reviewer.pk, ids)
        self.assertEqual(ids[0], self.reviewer.pk)
