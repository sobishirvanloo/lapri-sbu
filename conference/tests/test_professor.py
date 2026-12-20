"""End-to-end role checks with real sessions and synthetic accounts."""
import secrets

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.exceptions import PermissionDenied
from django.test import Client, TestCase
from django.urls import reverse

from accounts.forms import StyledPasswordChangeForm
from audit.models import AuditLog
from reviews.admin import AssignReviewerForm
from reviews.forms import build_review_form
from reviews.models import Assignment, Review
from reviews.services import criteria_for, finalize_review, paper_results
from tests.helpers import (
    PASSWORD,
    assign,
    make_paper,
    make_staff_admin,
    make_user,
    seed,
)

User = get_user_model()


from tests.helpers import without_interactive_challenge

@without_interactive_challenge
class ProfessorPortalTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.professor = make_user('faculty', 'professor', email='faculty@example.test')
        cls.reviewer = make_user('reader', 'reviewer', email='reader@example.test')
        cls.student = make_user('learner', 'student')
        cls.manager = make_staff_admin('chair', 'reviewer_admin', 'reviewer_admins')
        cls.students = make_staff_admin('registrar', 'student_admin', 'student_admins')
        cls.content = make_staff_admin('editor', 'creator_admin', 'creator_admins')
        cls.root = make_user('rootadmin', 'superadmin', is_staff=True, is_superuser=True)
        cls.own = assign(cls.reviewer, make_paper('OUR-01'))
        cls.other = assign(make_user('another', 'reviewer'), make_paper('THEIR-02'))

    def sign_in(self, user, area='professor', password=PASSWORD):
        return self.client.post(f'/{area}/login/', {'username': user.username, 'password': password})

    def test_professor_has_only_the_professor_portal(self):
        self.assertRedirects(self.sign_in(self.professor), '/professor/')
        page = self.client.get('/professor/')
        self.assertContains(page, 'پنل اساتید')
        self.assertNotContains(page, '/reviewer/')
        for path in ('/professor/lunch/', '/professor/dorm/', '/professor/password/change/'):
            self.assertContains(self.client.get(path), '/professor/')
        for path in ('/reviewer/', '/reviewer/oral/', '/reviewer/poster/',
                     '/reviewer/password/change/'):
            self.assertEqual(self.client.get(path).status_code, 404, path)
        for path in ('/student/', '/creator/'):
            self.assertEqual(self.client.get(path).status_code, 403, path)
        self.assertNotEqual(self.client.get('/reviewer/admin/').status_code, 200)
        self.client.logout()
        self.assertEqual(self.sign_in(self.professor, 'reviewer').status_code, 404)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_other_roles_are_not_professors_and_protected_links_require_login(self):
        self.assertRedirects(self.client.get('/professor/'), '/professor/login/?next=/professor/')
        for user in (self.student, self.manager, self.students, self.content):
            self.client.force_login(user)
            for path in ('/professor/', '/professor/lunch/', '/professor/dorm/',
                         '/professor/password/change/'):
                self.assertEqual(self.client.get(path).status_code, 403, (user.role, path))
        self.client.force_login(self.root)
        self.assertEqual(self.client.get('/professor/').status_code, 200)

    def test_public_entry_and_common_password(self):
        self.assertContains(self.client.get('/'), '/professor/login/')
        self.assertContains(self.client.get('/student/login/'), '/professor/login/')
        self.assertRedirects(self.sign_in(self.reviewer), '/professor/')
        new = secrets.token_urlsafe(28)
        page = self.client.post('/professor/password/change/', {
            'old_password': PASSWORD, 'new_password1': new, 'new_password2': new,
        }, follow=True)
        self.assertContains(page, 'href="/professor/"')
        self.assertEqual(self.client.get('/reviewer/').status_code, 404)
        self.assertTrue(AuditLog.objects.filter(user=self.reviewer, area='professor',
                                               event=AuditLog.Event.PASSWORD_CHANGED).exists())
        self.client.logout()
        self.assertRedirects(self.sign_in(self.reviewer, 'professor', new), '/professor/')

    def test_recovery_is_scoped_and_audited_in_the_right_portal(self):
        for user in (self.professor, self.reviewer):
            self.client.post('/professor/password/reset/', {'email': user.email})
        self.client.post('/reviewer/password/reset/', {'email': self.professor.email})
        self.assertEqual(len(mail.outbox), 2)
        for message in mail.outbox:
            self.assertIn('/professor/password/reset/', message.body)
        self.sign_in(self.reviewer)
        self.assertTrue(AuditLog.objects.filter(area='professor', event=AuditLog.Event.LOGIN_SUCCESS,
                                               user=self.reviewer).exists())

    def test_promoted_manager_cannot_vote_on_old_assignments(self):
        poster = assign(self.reviewer, make_paper('POSTER', kind='poster'))
        self.reviewer.role = 'reviewer_admin'
        self.reviewer.is_staff = True
        self.reviewer.save()
        self.reviewer.groups.set(self.manager.groups.all())
        self.client.force_login(self.reviewer)
        self.assertContains(self.client.get('/reviewer/admin/'), 'داوری با ورود مشترک')
        for kind, assignment in (('oral', self.own), ('poster', poster)):
            url = f'/reviewer/{kind}/{assignment.pk}/'
            self.assertEqual(self.client.get(url).status_code, 404)
            self.assertEqual(self.client.post(url, {'action': 'draft', 'notes': 'late'}).status_code, 404)
            self.assertEqual(self.client.post(url, self.final_payload(kind)).status_code, 404)
            self.assertFalse(Review.objects.filter(assignment=assignment).exists())
            self.assertEqual(paper_results(kind)['review_count'], 0)

    @staticmethod
    def final_payload(kind):
        return {
            'action': 'final', 'publishability': 'A',
            'standing': 'best_speaker' if kind == 'oral' else 'best_poster',
            'strengths': 'روش روشن', 'weaknesses': 'نیاز به توضیح',
            **{f'score_{c.pk}': c.max_score for c in criteria_for(kind)},
        }

    def test_password_change_in_flight_cannot_restore_revoked_role(self):
        new = secrets.token_urlsafe(30)
        form = StyledPasswordChangeForm(self.reviewer, {
            'old_password': PASSWORD, 'new_password1': new, 'new_password2': new,
        })
        self.assertTrue(form.is_valid())
        User.objects.filter(pk=self.reviewer.pk).update(role='professor')
        form.save()
        self.reviewer.refresh_from_db()
        self.assertEqual(self.reviewer.role, 'professor')
        self.assertTrue(self.reviewer.check_password(new))

    def test_current_session_can_use_public_entry_links_without_reauthentication(self):
        self.client.force_login(self.reviewer)
        self.assertRedirects(self.client.get('/professor/login/'), '/professor/')
        self.assertEqual(self.client.get('/reviewer/login/').status_code, 404)
        self.client.force_login(self.professor)
        self.assertEqual(self.client.get('/reviewer/login/').status_code, 404)
        self.assertRedirects(self.client.get('/professor/login/?next=/reviewer/'), '/professor/')

    def test_manual_provisioning_with_individual_passwords_and_no_email(self):
        for role, actor, site in (('professor', self.root, 'student'), ('student', self.students, 'student')):
            with self.subTest(role=role):
                password = secrets.token_urlsafe(26)
                self.client.force_login(actor)
                name = f'manual-{role}'
                response = self.client.post(f'/{site}/admin/accounts/user/add/', {
                    'username': name, 'role': role, 'is_active': 'on', 'usable_password': 'true',
                    'password1': password, 'password2': password, '_save': '1',
                })
                self.assertEqual(response.status_code, 302)
                person = User.objects.get(username=name)
                self.assertEqual(person.role, role)
                self.client.logout()
                self.assertRedirects(self.sign_in(person, role, password), f'/{role}/')
                self.assertEqual(len(mail.outbox), 0)

    def test_professor_profiles_are_editable_only_by_participant_manager(self):
        self.client.force_login(self.manager)
        users = '/reviewer/admin/accounts/user/'
        self.assertEqual(self.client.get(users).status_code, 404)
        self.assertNotEqual(self.client.get(f'{users}{self.professor.pk}/change/').status_code, 200)
        self.client.force_login(self.students)
        users = '/student/admin/accounts/user/'
        self.assertContains(self.client.get(users), self.professor.username)
        self.assertEqual(self.client.get(f'{users}{self.professor.pk}/change/').status_code, 200)
        audit = self.client.get('/student/admin/audit/auditlog/')
        self.assertNotContains(audit, self.professor.username)

    def test_direct_finalization_rechecks_the_reviewer(self):
        draft = Review.objects.create(assignment=self.own)
        User.objects.filter(pk=self.reviewer.pk).update(role='professor')
        with self.assertRaises(PermissionDenied):
            finalize_review(draft)
        draft.refresh_from_db()
        self.assertFalse(draft.is_final)
