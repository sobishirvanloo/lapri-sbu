import secrets
from unittest import mock

from django.contrib.auth.hashers import identify_hasher
from django.test import Client, TestCase

from accounts.models import RegistrationPolicy, User
from audit.models import AuditLog
from tests.helpers import make_staff_admin, seed


class RegistrationTests(TestCase):
    controls = '/student/admin/registration/'
    url = '/register/'

    @classmethod
    def setUpTestData(cls):
        seed()
        cls.manager = make_staff_admin('manager', 'student_admin', 'student_admins')
        cls.chair = make_staff_admin('chair', 'reviewer_admin', 'reviewer_admins')
        cls.root = User.objects.create_superuser(username='root')

    def setUp(self):
        self.staff = Client()
        self.staff.force_login(self.manager)
        self.secret = secrets.token_urlsafe(28)
        self.data = {
            'username': 'person', 'role': 'student', 'first_name': 'رضا', 'last_name': 'علمی',
            'institution': 'دانشگاه', 'email': 'person@example.test',
            'password1': self.secret, 'password2': self.secret,
        }

    def toggle(self, **data):
        response = self.staff.post(self.controls, {'action': 'sections', **data})
        self.assertRedirects(response, self.controls)

    def test_closed_by_default_and_role_gate(self):
        self.assertContains(self.staff.get('/student/admin/'), self.controls)
        self.assertEqual(self.client.post(self.url, self.data).status_code, 403)
        self.toggle(professor='on')
        self.assertEqual(self.client.post(self.url, self.data).status_code, 403)
        self.assertNotContains(self.client.get('/'), 'name="password1"')
        self.assertContains(self.client.get('/professor/login/'), '/register/?role=professor')
        self.assertNotContains(self.client.get('/student/login/'), '/register/?role=student')
        self.toggle()
        self.assertEqual(self.client.post(self.url, dict(self.data, role='professor')).status_code, 403)
        self.assertFalse(User.objects.filter(username='person').exists())

    def test_optional_email_and_institution(self):
        self.toggle(student='on', professor='on')
        for role in ('student', 'professor'):
            client = Client()
            url = f'{self.url}?role={role}'
            page = client.get(url)
            self.assertContains(page, '(اختیاری)', count=2)
            payload = dict(self.data, role=role, username=f'new_{role}')
            for key in ('email', 'institution'):
                payload.pop(key)
            self.assertRedirects(client.post(url, payload), f'/{role}/')
            person = User.objects.get(username=payload['username'])
            self.assertEqual((person.email, person.institution), ('', ''))

    def test_required_fields_and_invalid_email(self):
        self.toggle(student='on')
        for field in ('first_name', 'last_name', 'username', 'password1', 'password2', 'email'):
            value = 'invalid' if field == 'email' else ''
            response = self.client.post(self.url, {**self.data, field: value})
            self.assertIn(field, response.context['registration_form'].errors)

    def test_signup_from_each_portal(self):
        self.toggle(student='on', professor='on')
        self.assertNotContains(self.client.get('/'), '/register/')
        for role in ('student', 'professor'):
            url = f'/register/?role={role}'
            self.assertContains(self.client.get(f'/{role}/login/'), url)
            self.assertContains(self.client.get(url), f'type="hidden" name="role" value="{role}"')
            self.assertEqual(self.client.post(url, self.data).status_code, 302 if role == 'student' else 403)
            self.client.logout()
        self.toggle(student='on')
        self.assertNotContains(self.client.get('/register/?role=professor'), 'name="password1"')

    def test_registration_hash_session_and_existing_login(self):
        self.toggle(student='on', professor='on')
        for role in ('student', 'professor'):
            c = Client()
            payload = dict(self.data, role=role, username=role, email=f'{role}@example.test',
                           is_superuser='on', is_staff='on', groups='1')
            self.assertRedirects(c.post(self.url, payload), f'/{role}/')
            person = User.objects.get(username=role)
            self.assertEqual(person.role, role)
            self.assertEqual(person.institution, self.data['institution'])
            self.assertFalse(person.is_staff or person.is_superuser or person.groups.exists())
            self.assertEqual(identify_hasher(person.password).algorithm, 'argon2')
            self.assertTrue(person.check_password(self.secret))
            self.assertEqual(c.get('/reviewer/').status_code, 403)
            self.assertEqual(c.post(self.url, self.data).status_code, 403)
        self.toggle()
        self.assertRedirects(self.client.post('/student/login/', {'username': 'student', 'password': self.secret}), '/student/')
        self.assertNotIn(self.secret, str(list(AuditLog.objects.values())))

    def test_global_lock_cannot_be_overridden(self):
        self.toggle(student='on')
        root = Client()
        root.force_login(self.root)
        self.assertContains(root.get('/reviewer/admin/'), self.controls)
        self.assertRedirects(root.post(self.controls, {'action': 'lock', 'locked': 'on'}), self.controls)
        for action in ('lock', 'sections'):
            self.assertEqual(self.staff.post(self.controls, {'action': action, 'professor': 'on'}).status_code, 403)
        self.assertEqual(self.client.post(self.url, self.data).status_code, 403)
        self.assertRedirects(root.post(self.controls, {'action': 'lock'}), self.controls)
        self.assertEqual(self.client.post(self.url, dict(self.data, role='professor')).status_code, 403)
        self.assertRedirects(self.client.post(self.url, self.data), '/student/')

    def test_case_variant_username_taken_after_validation(self):
        self.toggle(student='on')
        current = RegistrationPolicy.current

        def competing_signup(*, for_update=False):
            if for_update:
                User.objects.create_user(username='Person', email='other@example.test', role='student')
            return current(for_update=for_update)

        with mock.patch.object(RegistrationPolicy, 'current', side_effect=competing_signup):
            response = self.client.post(self.url, self.data)

        self.assertEqual(response.status_code, 200)
        self.assertIn('username', response.context['registration_form'].errors)
        self.assertEqual(User.objects.get(username__iexact='person').username, 'Person')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_validation_and_privileges(self):
        self.toggle(student='on', professor='on')
        for role in ('reviewer', 'student_admin', 'superadmin', 'creator_admin', 'reviewer_admin'):
            self.assertEqual(self.client.post(self.url, dict(self.data, role=role)).status_code, 403)
        for changes in ({'password2': ''}, {'password1': '123', 'password2': '123'}, {'username': 'ROOT'}):
            page = self.client.post(self.url, {**self.data, **changes})
            self.assertContains(page, 'errorlist')
            self.assertNotContains(page, self.secret)
        self.assertFalse(User.objects.filter(username='person').exists())
        self.assertEqual(Client(enforce_csrf_checks=True).post(self.url, self.data).status_code, 403)
        self.staff.force_login(self.chair)
        self.assertNotEqual(self.staff.post(self.controls, {'action': 'sections'}).status_code, 200)
        self.assertRedirects(self.client.post(self.url, self.data), '/student/')
        self.assertContains(Client().post(self.url, dict(self.data, username='another')), 'errorlist')
        self.assertFalse(User.objects.filter(username='another').exists())
