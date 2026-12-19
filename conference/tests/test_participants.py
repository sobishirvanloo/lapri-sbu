import secrets

from django.test import Client, TestCase
from django.urls import reverse

from accounts.models import User
from audit.models import AuditLog
from tests.helpers import make_staff_admin, make_user, seed


from tests.helpers import without_interactive_challenge

@without_interactive_challenge
class ParticipantTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.manager = make_staff_admin('registrar', 'student_admin', 'student_admins')
        cls.chair = make_staff_admin('chair', 'reviewer_admin', 'reviewer_admins')
        cls.student = make_user('learner', 'student')
        cls.prof = make_user('faculty', 'professor')
        cls.dual = make_user('reader', 'reviewer', email='reader@example.test')
        cls.root = User.objects.create_superuser(username='root')

    def setUp(self):
        self.client.force_login(self.manager)

    def test_dashboard_and_directory(self):
        for url in ('/student/', '/student/admin/'):
            page = self.client.get(url)
            for label in ('مدیریت شرکت‌کنندگان', 'مدیریت دانشجویان', 'مدیریت اساتید',
                          'مدیریت حساب‌ها', 'تغذیه', 'اسکان', 'گزارش‌گیری و آمار'):
                self.assertContains(page, label)
            self.assertContains(page, 'غیرفعال', count=2)
            self.assertNotContains(page, '/student/lunch/')
            self.assertNotContains(page, '/reviewer/admin/')
            self.assertEqual(page.context['stats']['total'], 3)
            self.assertEqual(page.context['stats']['faculty'], 2)
        people = self.client.get('/student/admin/participants/')
        self.assertContains(people, 'learner')
        professors = self.client.get('/student/admin/professors/')
        self.assertNotContains(professors, 'learner')
        for page in (people, professors):
            self.assertContains(page, 'faculty')
            self.assertContains(page, 'reader')
            self.assertNotContains(page, 'chair')
        self.assertNotContains(self.client.get('/student/admin/participants/?q=learner'), 'reader')

    def test_add_and_edit_professor_without_review_rights(self):
        pwd = secrets.token_urlsafe(30)
        data = {'username': 'faculty-new', 'password1': pwd, 'password2': pwd,
                'role': 'reviewer', 'is_superuser': 'on', 'is_staff': 'on'}
        res = self.client.post('/student/admin/professors/add/', data)
        self.assertEqual(res.status_code, 302)
        person = User.objects.get(username='faculty-new')
        self.assertTrue(person.check_password(pwd))
        url = f'/student/admin/professors/{person.pk}/'
        self.assertContains(self.client.get(url), 'name="first_name"')
        self.assertEqual(self.client.post(url, dict(data, first_name='مریم', is_active='on')).status_code, 302)
        person.refresh_from_db()
        self.assertEqual(person.first_name, 'مریم')
        self.assertEqual(person.role, 'professor')
        self.assertFalse(person.is_superuser or person.is_staff or person.groups.exists())
        events = AuditLog.objects.filter(user=self.manager, area='student', details__target_id=person.pk)
        self.assertEqual(events.count(), 2)
        self.assertNotIn(pwd, str(list(events.values())))
        c = Client()
        self.assertEqual(c.post('/professor/login/', {'username': person.username, 'password': pwd}).status_code, 302)
        self.assertEqual(c.get('/reviewer/').status_code, 403)

    def test_read_only_including_open_form_and_bulk_actions(self):
        url = f'/student/admin/professors/{self.prof.pk}/'
        self.assertEqual(self.client.get(url).status_code, 200)
        c = Client()
        c.force_login(self.chair)
        c.post(reverse('reviewer_admin:professor_access'), {'user_id': self.prof.pk, 'operation': 'grant'})
        for person in (self.dual, self.prof):
            detail = f'/student/admin/professors/{person.pk}/'
            self.assertContains(self.client.get(detail), 'فقط مشاهده')
            self.assertNotContains(self.client.get(detail), 'name="first_name"')
            self.assertEqual(self.client.post(detail, {'first_name': 'edited', 'role': 'professor'}).status_code, 403)
            users = '/student/admin/accounts/user/'
            for action in ('change/', 'password/', 'delete/'):
                self.assertNotEqual(self.client.get(f'{users}{person.pk}/{action}').status_code, 200)
            self.client.post(users, {'action': 'deactivate_users', '_selected_action': person.pk})
            person.refresh_from_db()
            self.assertTrue(person.is_active and person.is_reviewer)
            self.assertFalse(person.first_name)
        self.assertNotEqual(self.client.get(reverse('reviewer_admin:professor_access')).status_code, 200)

    def test_access_is_scoped(self):
        for target in (self.manager, self.chair, self.student, self.root):
            self.assertEqual(self.client.get(f'/student/admin/professors/{target.pk}/').status_code, 404)
        for actor in (self.chair, self.student, self.prof, self.dual):
            self.client.force_login(actor)
            for path in ('professors/', 'participants/', 'professors/add/', f'professors/{self.prof.pk}/'):
                self.assertNotEqual(self.client.get('/student/admin/' + path).status_code, 200)
        self.client.force_login(self.student)
        self.assertNotContains(self.client.get('/student/'), 'مدیریت حساب‌ها')
        self.client.force_login(self.root)
        self.assertContains(self.client.get('/student/admin/professors/'), 'faculty')

    def test_no_group_no_admin_data_and_post_requires_csrf(self):
        c = Client(enforce_csrf_checks=True)
        c.force_login(self.manager)
        self.assertEqual(c.post('/student/admin/professors/add/', {}).status_code, 403)
        self.manager.groups.clear()
        self.assertNotEqual(self.client.get('/student/admin/professors/').status_code, 200)
        self.assertEqual(self.client.get('/student/').status_code, 403)
