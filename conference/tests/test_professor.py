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
                     '/reviewer/password/change/', '/student/', '/creator/'):
            self.assertEqual(self.client.get(path).status_code, 403, path)
        self.assertNotEqual(self.client.get('/reviewer/admin/').status_code, 200)
        self.client.logout()
        self.assertEqual(self.sign_in(self.professor, 'reviewer').status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_reviewer_switches_in_both_directions_with_one_account(self):
        for area in ('reviewer', 'professor'):
            with self.subTest(area=area):
                self.assertRedirects(self.sign_in(self.reviewer, area), f'/{area}/')
                self.assertContains(self.client.get('/professor/'), 'href="/reviewer/"')
                dash = self.client.get('/reviewer/')
                self.assertContains(dash, 'href="/professor/"')
                self.assertContains(dash, 'OUR-01')
                self.assertNotContains(dash, 'THEIR-02')
                self.assertEqual(self.client.get(f'/reviewer/oral/{self.own.pk}/').status_code, 200)
                self.assertEqual(self.client.get(f'/reviewer/oral/{self.other.pk}/').status_code, 404)
                self.assertEqual(int(self.client.session['_auth_user_id']), self.reviewer.pk)
                self.assertEqual(self.client.post(f'/{area}/logout/').status_code, 302)
                for panel in ('professor', 'reviewer'):
                    self.assertEqual(self.client.get(f'/{panel}/').status_code, 302)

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
        self.assertEqual(self.client.get('/reviewer/').status_code, 200)
        self.assertTrue(AuditLog.objects.filter(user=self.reviewer, area='professor',
                                               event=AuditLog.Event.PASSWORD_CHANGED).exists())
        self.client.logout()
        self.assertRedirects(self.sign_in(self.reviewer, 'reviewer', new), '/reviewer/')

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

    def test_manager_and_superadmin_toggle_only_review_access_in_live_session(self):
        url = reverse('reviewer_admin:professor_access')
        for actor in (self.manager, self.root):
            with self.subTest(actor=actor.username):
                admin = Client()
                admin.force_login(actor)
                self.assertContains(admin.get('/reviewer/admin/'), url)
                page = admin.get(url)
                self.assertContains(page, self.professor.username)
                self.assertNotContains(page, self.student.username)
                self.client.force_login(self.professor)
                data = {'user_id': self.professor.pk, 'operation': 'grant'}
                self.assertRedirects(admin.post(url, data), url)
                self.assertEqual(self.client.get('/reviewer/').status_code, 200)
                self.assertEqual(self.client.get('/professor/').status_code, 200)
                self.professor.refresh_from_db()
                self.assertTrue(self.professor.is_reviewer)
                self.assertFalse(self.professor.is_staff)
                self.assertFalse(self.professor.groups.exists())
                self.assertTrue(self.professor.check_password(PASSWORD))
                self.assertRedirects(admin.post(url, dict(data, operation='revoke')), url)
                self.assertEqual(self.client.get('/reviewer/').status_code, 403)
                self.assertEqual(self.client.get('/professor/').status_code, 200)
                changes = AuditLog.objects.filter(user=actor, event=AuditLog.Event.ADMIN_CHANGE,
                                                  area='reviewer', details__target_id=self.professor.pk)
                self.assertEqual(changes.count(), 2)
                self.professor.refresh_from_db()
                self.assertEqual(self.professor.role, 'professor')

    def test_no_cross_role_changes_or_anonymous_post(self):
        url = reverse('reviewer_admin:professor_access')
        data = {'user_id': self.professor.pk, 'operation': 'grant'}
        for actor in (None, self.student, self.professor, self.reviewer, self.students, self.content):
            c = Client()
            if actor:
                c.force_login(actor)
            self.assertNotEqual(c.get(url).status_code, 200)
            c.post(url, data)
            self.professor.refresh_from_db()
            self.assertEqual(self.professor.role, 'professor')
        c = Client(enforce_csrf_checks=True)
        c.force_login(self.manager)
        self.assertEqual(c.post(url, data).status_code, 403)
        self.client.force_login(self.manager)
        for target in (self.root, self.student, self.manager, self.students):
            role = target.role
            self.client.post(url, dict(data, user_id=target.pk))
            target.refresh_from_db()
            self.assertEqual(target.role, role)
        self.client.post(url, dict(data, operation='admin'))
        self.professor.refresh_from_db()
        self.assertEqual(self.professor.role, 'professor')

    def test_revocation_stops_pending_writes_without_deleting_reviews(self):
        self.client.force_login(self.reviewer)
        draft = Review.objects.create(assignment=self.own, notes='previous')
        previous = assign(self.reviewer, make_paper('PREVIOUS', kind='poster'))
        final = Review.objects.create(assignment=previous, status=Review.Status.FINAL)
        payload = {'action': 'draft', 'notes': 'later'}
        form = build_review_form(draft, data=payload)
        self.assertTrue(form.is_valid())
        c = Client()
        c.force_login(self.manager)
        c.post(reverse('reviewer_admin:professor_access'),
               {'user_id': self.reviewer.pk, 'operation': 'revoke'})
        self.assertEqual(self.client.get('/professor/').status_code, 200)
        for path in (f'/reviewer/oral/{self.own.pk}/', f'/reviewer/poster/{previous.pk}/',
                     f'/reviewer/print/{previous.pk}/'):
            self.assertEqual(self.client.get(path).status_code, 403)
            self.assertEqual(self.client.post(path, payload).status_code, 403)
        with self.assertRaises(PermissionDenied):
            form.save()
        draft.refresh_from_db()
        final.refresh_from_db()
        self.assertEqual(draft.notes, 'previous')
        self.assertTrue(final.is_final)
        self.assertEqual(Assignment.objects.filter(reviewer=self.reviewer).count(), 2)

    def test_promoted_manager_cannot_vote_on_old_assignments(self):
        poster = assign(self.reviewer, make_paper('POSTER', kind='poster'))
        self.reviewer.role = 'reviewer_admin'
        self.reviewer.is_staff = True
        self.reviewer.save()
        self.reviewer.groups.set(self.manager.groups.all())
        self.client.force_login(self.reviewer)
        self.assertNotContains(self.client.get('/reviewer/'), '/reviewer/oral/')
        self.assertContains(self.client.get('/reviewer/'), 'دسترسی داوری اساتید')
        for kind, assignment in (('oral', self.own), ('poster', poster)):
            url = f'/reviewer/{kind}/{assignment.pk}/'
            self.assertEqual(self.client.get(url).status_code, 403)
            self.assertEqual(self.client.post(url, {'action': 'draft', 'notes': 'late'}).status_code, 403)
            self.assertEqual(self.client.post(url, self.final_payload(kind)).status_code, 403)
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

    def test_historical_results_and_unstarted_assignments_survive_revocation(self):
        poster = assign(self.reviewer, make_paper('POSTER', kind='poster'))
        self.client.force_login(self.reviewer)
        self.assertEqual(self.client.post(f'/reviewer/oral/{self.own.pk}/', self.final_payload('oral')).status_code, 302)
        result = paper_results('oral')['rows'][0]
        self.assertEqual(result['review_count'], 1)
        self.assertGreater(result['avg_total'], 0)
        pending = build_review_form(Review(assignment=poster), data=self.final_payload('poster'))
        self.assertTrue(pending.is_valid())
        admin = Client()
        admin.force_login(self.manager)
        url = reverse('reviewer_admin:professor_access')
        for operation in ('revoke', 'revoke'):
            self.assertRedirects(admin.post(url, {'operation': operation, 'user_id': self.reviewer.pk}), url)
        self.assertFalse(AssignReviewerForm({'reviewer': self.reviewer.pk}).is_valid())
        self.assertEqual(self.client.post(f'/reviewer/poster/{poster.pk}/', self.final_payload('poster')).status_code, 403)
        with self.assertRaises(PermissionDenied):
            pending.save()
        self.assertFalse(Review.objects.filter(assignment=poster).exists())
        self.assertEqual(paper_results('oral')['rows'][0], result)
        self.assertEqual(paper_results('poster')['review_count'], 0)
        admin.post(url, {'operation': 'grant', 'user_id': self.reviewer.pk})
        self.assertTrue(AssignReviewerForm({'reviewer': self.reviewer.pk}).is_valid())
        self.assertEqual(self.client.get(f'/reviewer/poster/{poster.pk}/').status_code, 200)
        self.assertEqual(self.client.post(f'/reviewer/oral/{self.own.pk}/', self.final_payload('oral')).status_code, 403)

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
        self.assertRedirects(self.client.get('/reviewer/login/'), '/reviewer/')
        self.client.force_login(self.professor)
        self.assertEqual(self.client.get('/reviewer/login/').status_code, 200)
        self.assertRedirects(self.client.get('/professor/login/?next=/reviewer/'), '/professor/')

    def test_manual_provisioning_with_individual_passwords_and_no_email(self):
        for role, actor, site in (('professor', self.root, 'reviewer'),
                                  ('reviewer', self.manager, 'reviewer'),
                                  ('student', self.students, 'student')):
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
        self.assertNotContains(self.client.get(users), self.professor.username)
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
