import csv
from concurrent.futures import ThreadPoolExecutor
from io import StringIO
from threading import Barrier

from django.core.cache import cache
from django.contrib.auth.hashers import make_password
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connections
from django.test import Client, TestCase, TransactionTestCase, override_settings, skipUnlessDBFeature
from django.urls import reverse

from accounts.models import User
from reviews.models import Criterion, SharedEntry, SharedReview, SharedReviewAccess
from reviews.shared_admin import wrapped_pdf_rows
from tests.helpers import assign, make_paper, make_reviewer, make_staff_admin, seed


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

    def test_only_reviewer_admin_sees_both_login_links(self):
        self.configure()
        paths = [reverse('reviewer_admin:index'), reverse('reviewer_admin:shared_review_access'),
                 reverse('reviewer_admin:shared_review_dashboard')]
        links = [self.url('login', kind) for kind in ('oral', 'poster')]
        root = User.objects.create_superuser(username='qa-root', password=None)
        other_admin = make_staff_admin('qa-participants', User.Roles.STUDENT_ADMIN, 'student_admins')
        wrong_role = make_staff_admin('qa-wrong-role', User.Roles.STUDENT_ADMIN, 'reviewer_admins')
        for path in paths:
            response = self.client.get(path)
            self.assertIn('no-cache', response['Cache-Control'])
            for link in links:
                self.assertContains(response, f'href="{link}"')
            for user in (None, make_reviewer(f'qa-reviewer-{len(path)}'), other_admin, wrong_role, root):
                with self.subTest(path=path, role=getattr(user, 'role', None)):
                    client = Client()
                    if user:
                        client.force_login(user)
                    response = client.get(path)
                    self.assertEqual(response.status_code, 200 if user == root else 302)
                    for link in links:
                        self.assertNotIn(link.encode(), response.content)
        desk = Client()
        self.enter('oral', desk)
        self.assertEqual(desk.get(paths[-1]).status_code, 302)
        for path in ('/', self.url('index', 'oral'), links[0], links[1]):
            response = desk.get(path)
            for link in links:
                self.assertNotContains(response, f'href="{link}"')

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

    def test_live_suggestions_are_scoped_and_rank_exact_then_prefix(self):
        from django.urls import resolve

        self.configure()
        url = self.url('suggest', 'oral')
        self.assertEqual(resolve(url).url_name, 'shared_suggest')
        for code in ('001', '001-A', '001-B', 'X001', '999'):
            SharedEntry.objects.create(kind='oral', code=code)
        SharedEntry.objects.create(kind='poster', code='001-POSTER')
        judge = Client()
        self.assertEqual(judge.get(url, {'q': '001'}).status_code, 403)
        self.enter('poster', judge)
        self.assertEqual(judge.get(url, {'q': '001'}).status_code, 403)
        self.enter('oral', judge)
        response = judge.get(url, {'q': '۰۰١'})
        self.assertIn('no-store', response['Cache-Control'])
        self.assertEqual([row['code'] for row in response.json()['results']], ['001', '001-A', '001-B', 'X001'])
        self.assertEqual(judge.get(url).json()['results'], [])
        self.assertEqual(judge.get(url, {'q': 'bad <query>'}).json()['results'], [])
        self.assertContains(judge.get(self.url('index', 'oral')), url)
        SharedEntry.objects.bulk_create([SharedEntry(kind='oral', code=f'001-Z{i}') for i in range(10)])
        self.assertEqual(len(judge.get(url, {'q': '001'}).json()['results']), 8)

    def test_oral_rubric_is_independent_of_seed_state(self):
        from reviews.shared import make_form

        rows = Criterion.objects.filter(form_kind='oral')
        rows.filter(order=1).update(text='old label', max_score=1, is_active=False)
        rows.filter(order=14).delete()
        form = make_form(SharedEntry(kind='oral', code='FORM'))
        self.assertEqual([c.order for c in form.criteria], list(range(1, 15)))
        self.assertEqual([c.max_score for c in form.criteria], [10, 5, 5, 5, 10, 10, 5, 5, 5, 10, 5, 5, 10, 10])
        self.assertEqual(form.criteria[0].text, 'نوآوری و اصالت علمی پژوهش')
        self.assertTrue(make_form(SharedEntry(kind='oral', code='FORM'), {
            **{f'score_{c.pk}': '1' for c in form.criteria}, 'standing': 'honorable',
            'publishability': 'A', 'strengths': 'نمونه', 'weaknesses': 'نمونه',
        }).is_valid())

    def test_oral_document_metadata_survives_edit_and_exports(self):
        self.configure()
        judge = Client()
        self.enter('oral', judge)
        entry = SharedEntry.objects.create(kind='oral', code='DOC-001')
        url = self.url('form', 'oral', entry.pk)
        fields = dict(paper_title='عنوان نمونه', speaker_name='سخنران نمونه',
                      corresponding_author='نویسنده نمونه', subject_area='اپتیک',
                      reviewer_name='داور نمونه', session_hall='سالن نمونه',
                      reviewer_signature='امضای نمونه', review_date='۱۴۰۵/۰۹/۲۹')
        response = judge.get(url)
        for field in fields:
            self.assertContains(response, f'name="{field}"')
        self.assertContains(response, 'بخش دوم ـ جدول یکپارچه امتیازدهی')
        self.assertEqual(len(response.context['form'].criteria), 14)
        self.assertEqual(response.context['limits']['total'], 100)
        self.assertEqual(judge.post(url, {**self.data('oral'), **fields, 'code': 'FORGED'}).status_code, 302)
        record = entry.forms.get()
        self.assertEqual({k: record.answers[k] for k in fields}, fields)
        edit = reverse('reviewer_admin:shared_review_edit', args=[record.pk])
        self.assertContains(self.client.get(edit), fields['reviewer_signature'])
        fields['paper_title'] = 'عنوان اصلاح‌شده'
        self.assertEqual(self.client.post(edit, {**self.data('oral'), **fields}).status_code, 302)
        record.refresh_from_db()
        dashboard = reverse('reviewer_admin:shared_review_dashboard')
        csv_result = self.client.get(dashboard, {'export': 'csv'})
        self.assertEqual(csv_result.content, self.client.get(dashboard, {'export': 'csv', 'selected': record.pk}).content)
        self.assertTrue(self.client.get(dashboard, {'export': 'pdf', 'selected': record.pk}).content.startswith(b'%PDF-'))
        row = next(csv.DictReader(StringIO(csv_result.content.decode('utf-8-sig'))))
        pdf_details = ' '.join(line for _, line in wrapped_pdf_rows([record]))
        self.assertIn('DOC-001', row.values())
        for value in fields.values():
            self.assertIn(value, row.values())
            self.assertIn(value, pdf_details)

    def test_shared_form_validates_scores_and_ignores_client_totals(self):
        from audit.models import AuditLog

        self.configure()
        for kind in ('oral', 'poster'):
            judge = Client()
            self.enter(kind, judge)
            entry = SharedEntry.objects.create(kind=kind, code='FORM-001')
            url = self.url('form', kind, entry.pk)
            valid = self.data(kind)
            field = next(name for name in valid if name.startswith('score_'))
            for bad in ('', '-1', '1.5', '999'):
                with self.subTest(kind=kind, bad=bad):
                    result = judge.post(url, {**valid, field: bad})
                    self.assertEqual(result.status_code, 200)
                    self.assertIn(field, result.context['form'].errors)
                    self.assertFalse(entry.forms.exists())
            result = judge.post(url, {**valid, field: '۰', 'total': '999999', 'action': 'draft'})
            self.assertEqual(result.status_code, 302)
            record = entry.forms.get()
            self.assertEqual(record.total, sum(v for k, v in record.answers.items() if k.startswith('score_')))
            self.assertEqual(record.answers[field], 0)
            self.assertTrue(AuditLog.objects.filter(event=AuditLog.Event.REVIEW_FINALIZED,
                                                    object_repr=f'{kind}:{entry.code}').exists())
            self.assertEqual(judge.post(url, valid).status_code, 409)
            self.assertEqual(entry.forms.count(), 1)

    def test_long_pdf_answer_keeps_its_tail(self):
        self.configure()
        judge = Client()
        self.enter('oral', judge)
        entry = SharedEntry.objects.create(kind='oral', code='LONG-001')
        notes = ('این خط برای بررسی ادامه متن در گزارش چندصفحه‌ای است.\n' * 35) + 'پایان پاسخ'
        self.assertEqual(judge.post(self.url('form', 'oral', entry.pk), {
            **self.data('oral'), 'notes': notes,
        }).status_code, 302)
        rows = list(wrapped_pdf_rows(entry.forms.select_related('entry')))
        self.assertGreater(len(rows), 25)
        self.assertIn((f'{entry.get_kind_display()} · {entry.code} · فرم 1', 'پایان پاسخ'), rows)
        pdf = self.client.get(reverse('reviewer_admin:shared_review_dashboard'), {'export': 'pdf', 'code': entry.code})
        self.assertEqual(pdf['Content-Type'], 'application/pdf')
        self.assertGreater(pdf.content.count(b'/Type /Page\n'), 1)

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
        self.assertEqual(client.get(self.url('suggest', 'oral'), {'q': '123'}).status_code, 403)
        self.assertFalse(entry.forms.exists())

    def test_legacy_assignment_workflow_is_not_exposed_even_before_setup(self):
        reviewer = make_reviewer()
        assignment = assign(reviewer, make_paper())
        retired = ('/reviewer/', '/reviewer/login/', '/reviewer/oral/', '/reviewer/poster/',
                   f'/reviewer/oral/{assignment.pk}/', f'/reviewer/print/{assignment.pk}/',
                   f'/reviewer/paper/{assignment.pk}/download/', '/reviewer/admin/reviews/assignment/add/',
                   '/reviewer/admin/reviews/paper/bulk-upload/', '/reviewer/admin/reviews/review/results/',
                   '/reviewer/admin/accounts/user/professor-access/')
        self.client.force_login(self.admin)
        for path in retired:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 404)
                self.assertEqual(self.client.post(path, {}).status_code, 404)
        home = self.client.get('/')
        self.assertNotContains(home, '/reviewer/login/')
        self.assertNotContains(home, '/reviewer/shared/')
        self.assertContains(self.client.get(reverse('reviewer_admin:index')), 'بارگذاری شماره‌ها')
        self.assertTrue(type(assignment).objects.filter(pk=assignment.pk).exists())

    def test_legacy_review_remains_stored_after_shared_setup(self):
        from reviews.models import Review

        assignment = assign(make_reviewer(), make_paper())
        previous = Review.objects.create(assignment=assignment)
        self.configure()
        previous.refresh_from_db()
        self.assertEqual(previous.status, 'draft')
        self.assertFalse(SharedReview.objects.exists())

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


@skipUnlessDBFeature('has_select_for_update')
@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class ConcurrentSharedReviewsTests(TransactionTestCase):
    def test_simultaneous_requests_cannot_exceed_capacity(self):
        seed()
        cache.clear()
        password = 'local-test-passphrase-56'
        SharedReviewAccess.objects.create(pk=1, username='desk', password=make_password(password))
        for kind, cap in (('oral', 2), ('poster', 1)):
            with self.subTest(kind=kind):
                entry = SharedEntry.objects.create(kind=kind, code='001')
                login_url = reverse('reviews:shared_login', args=[kind])
                form_url = reverse('reviews:shared_form', args=[kind, entry.pk])
                data = {f'score_{pk}': '1' for pk in Criterion.objects.filter(
                    form_kind=kind, is_active=True,
                ).values_list('pk', flat=True)}
                data.update(standing='honorable', publishability='A', strengths='نمونه', weaknesses='نمونه')
                judges = [Client() for _ in range(cap + 1)]
                for judge in judges:
                    self.assertEqual(judge.post(login_url, {'username': 'desk', 'password': password}).status_code, 302)
                barrier = Barrier(len(judges), timeout=10)

                def submit(judge):
                    try:
                        barrier.wait()
                        return judge.post(form_url, data).status_code
                    finally:
                        connections.close_all()

                with ThreadPoolExecutor(max_workers=len(judges)) as pool:
                    self.assertCountEqual(list(pool.map(submit, judges)), [302] * cap + [409])
                self.assertCountEqual(entry.forms.values_list('slot', flat=True), range(1, cap + 1))
