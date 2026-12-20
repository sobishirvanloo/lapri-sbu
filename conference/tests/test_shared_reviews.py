import csv
from io import StringIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from reviews.models import Criterion, SharedEntry, SharedReview, SharedReviewAccess
from tests.helpers import assign, make_paper, make_reviewer, make_staff_admin, seed
from accounts.models import User


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class SharedReviewsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.admin = make_staff_admin('shared-manager', User.Roles.REVIEWER_ADMIN, 'reviewer_admins')

    def url(self, name, *args):
        return reverse(f'reviews:shared_{name}', args=args)

    def setUp(self):
        cache.clear()

    def configure(self):
        self.client.force_login(self.admin)
        res = self.client.post(reverse('reviewer_admin:shared_review_access'), {
            'username': 'desk', 'password': 'local-test-passphrase-56',
        })
        self.assertEqual(res.status_code, 302)
        self.assertNotEqual(SharedReviewAccess.objects.get().password, 'local-test-passphrase-56')

    def enter(self, kind, client):
        res = client.post(self.url('login', kind), {'username': 'desk', 'password': 'local-test-passphrase-56'})
        self.assertRedirects(res, self.url('index', kind))

    def data(self, kind):
        return {
            **{f'score_{c.pk}': '۱' for c in Criterion.objects.filter(form_kind=kind, is_active=True)},
            'standing': 'honorable', 'publishability': 'A', 'strengths': 'ارائه دقیق',
            'weaknesses': 'شرح نتایج', 'notes': 'متن تکمیلی',
        }

    def test_shared_access_and_submission_capacity(self):
        self.configure()
        for kind, count in [('oral', 2), ('poster', 1)]:
            entry = SharedEntry.objects.create(kind=kind, code='001')
            clients = [Client() for _ in range(count + 1)]
            url = self.url('form', kind, entry.pk)
            self.assertEqual(clients[0].get(url).status_code, 302)
            for client in clients:
                self.enter(kind, client)
            self.assertContains(clients[0].get(self.url('index', kind), {'q': '۰۰۱'}), url)
            wrong_kind = 'poster' if kind == 'oral' else 'oral'
            self.assertEqual(clients[0].get(self.url('index', wrong_kind)).status_code, 302)
            for client in clients[:count]:
                response = client.post(url, self.data(kind))
                self.assertEqual(response.status_code, 302, getattr(response.context and response.context.get('form'), 'errors', ''))
            self.assertEqual(clients[-1].post(url, self.data(kind)).status_code, 409)
            self.assertEqual(list(entry.forms.order_by('slot').values_list('slot', flat=True)), list(range(1, count + 1)))

    def test_import_manage_and_export(self):
        url = reverse('reviewer_admin:shared_review_dashboard')
        self.assertEqual(self.client.get(url).status_code, 302)
        self.configure()
        for filename, data, expected in [('invalid.csv', b'code\n1,2\n', 200), ('valid.csv', b'code\n001\n002\n001\n', 302)]:
            response = self.client.post(url, {'kind': 'oral', 'file': SimpleUploadedFile(filename, data)})
            self.assertEqual(response.status_code, expected)
            self.assertEqual(SharedEntry.objects.count(), 0 if expected == 200 else 2)
        client = Client()
        self.enter('oral', client)
        entry = SharedEntry.objects.get(code='001')
        client.post(self.url('form', 'oral', entry.pk), self.data('oral'))
        review = SharedReview.objects.get()
        edit = reverse('reviewer_admin:shared_review_edit', args=[review.pk])
        self.assertContains(self.client.get(edit), 'متن تکمیلی')
        self.assertEqual(self.client.post(edit, {**self.data('oral'), 'notes': 'اصلاح مدیر'}).status_code, 302)
        export = self.client.get(url, {'export': 'csv', 'code': '001'})
        rows = list(csv.DictReader(StringIO(export.content.decode('utf-8-sig'))))
        self.assertEqual(len(rows), 1)
        self.assertIn('اصلاح مدیر', rows[0].values())
        self.assertIn('001', rows[0].values())
        self.assertTrue(self.client.get(url, {'export': 'pdf'}).content.startswith(b'%PDF-'))
        delete = reverse('reviewer_admin:shared_review_delete', args=[review.pk])
        self.assertEqual(self.client.get(delete).status_code, 200)
        self.assertTrue(SharedReview.objects.exists())
        self.assertEqual(self.client.post(delete, {}).status_code, 302)
        self.assertFalse(SharedReview.objects.exists())

    def test_password_rotation_and_direct_route_protection(self):
        self.configure()
        entry = SharedEntry.objects.create(kind='oral', code='123')
        client = Client()
        self.enter('oral', client)
        self.assertEqual(client.get(reverse('reviewer_admin:shared_review_dashboard')).status_code, 302)
        self.assertEqual(client.post(self.url('form', 'oral', entry.pk), {}).status_code, 200)
        self.assertFalse(entry.forms.exists())
        login_url = self.url('login', 'oral')
        self.assertEqual(Client(enforce_csrf_checks=True).post(login_url, {}).status_code, 403)
        self.assertEqual(self.client.post(reverse('reviewer_admin:shared_review_access'), {
            'username': 'desk', 'password': 'a-new-shared-password-98',
        }).status_code, 302)
        self.assertRedirects(client.get(self.url('index', 'oral')), login_url)
        self.assertFalse(entry.forms.exists())

    def test_activation_preserves_legacy_review_but_disables_legacy_submission(self):
        reviewer = make_reviewer()
        assignment = assign(reviewer, make_paper())
        legacy = Client()
        legacy.force_login(reviewer)
        url = reverse('reviews:oral_detail', args=[assignment.pk])
        self.assertEqual(legacy.post(url, {**self.data('oral'), 'action': 'draft'}).status_code, 302)
        self.configure()
        self.assertEqual(legacy.post(url, {**self.data('oral'), 'action': 'final'}).status_code, 403)
        self.assertEqual(assignment.review.status, 'draft')
        self.assertEqual(legacy.get(url).status_code, 200)
        self.assertNotContains(self.client.get('/'), self.url('login', 'oral'))
        self.assertNotContains(self.client.get('/'), self.url('login', 'poster'))

    def test_bulk_export_contains_every_field_and_keeps_kinds_separate(self):
        self.configure()
        dashboard = reverse('reviewer_admin:shared_review_dashboard')
        for kind in ('oral', 'poster'):
            upload = SimpleUploadedFile('codes.csv', 'شماره\n۰۰۱\n'.encode())
            self.assertEqual(self.client.post(dashboard, {'kind': kind, 'file': upload}).status_code, 302)
            entry = SharedEntry.objects.get(kind=kind, code='001')
            judge = Client()
            self.enter(kind, judge)
            self.assertEqual(judge.post(self.url('form', kind, entry.pk), self.data(kind)).status_code, 302)
        response = self.client.get(dashboard, {'export': 'csv', 'code': '001'})
        rows = list(csv.DictReader(StringIO(response.content.decode('utf-8-sig'))))
        self.assertEqual(len(rows), 2)
        for review in SharedReview.objects.select_related('entry'):
            row = next(r for r in rows if r['نوع ارائه'] == review.entry.get_kind_display())
            for criterion in review.rubric:
                header = f"{review.entry.get_kind_display()} | {criterion['text']} | سقف {criterion['max_score']} | {criterion['pk']}"
                self.assertEqual(row[header], '1')
            if review.entry.kind == 'oral':
                self.assertEqual(row['نقاط قوت'], 'ارائه دقیق')
                self.assertEqual(row['نقاط ضعف و پیشنهادها'], 'شرح نتایج')
                self.assertEqual(row['توضیحات تکمیلی'], 'متن تکمیلی')
            self.assertTrue(row['قابلیت انتشار'])
            self.assertTrue(row['ارزیابی نهایی'])
            one = self.client.get(dashboard, {'export': 'csv', 'selected': review.pk})
            self.assertEqual(len(list(csv.DictReader(StringIO(one.content.decode('utf-8-sig'))))), 1)
