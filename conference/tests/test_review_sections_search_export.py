"""Reviewer access windows, searchable assignments, and complete admin exports."""
import csv
import io
from tempfile import TemporaryDirectory

from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from reviews.models import Assignment, Paper, Review, ReviewSection
from tests.helpers import assign, make_paper, make_reviewer, make_staff_admin, seed
from tests.test_bulk_paper_upload import _csv_upload, _pdf_bytes, _zip_upload


class ReviewSectionWorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.admin = make_staff_admin('section-admin', User.Roles.REVIEWER_ADMIN, 'reviewer_admins')
        cls.reviewer = make_reviewer('section-reviewer')

    def setUp(self):
        self.enterContext(override_settings(MEDIA_ROOT=self.enterContext(TemporaryDirectory())))

    def test_uploaded_csv_category_stays_closed_until_admin_opens_it(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse('reviewer_admin:reviews_paper_bulk_upload'), {
            'category': 'اپتیک', 'kind': 'oral', 'reviewer': self.reviewer.pk,
            'zip_file': _zip_upload([('S-10.pdf', _pdf_bytes())]),
            'metadata_file': _csv_upload([
                ['شماره مقاله', 'عنوان مقاله', 'نویسندگان', 'سالن'],
                ['S-10', 'جستجوی نور', 'نویسنده آزمون', 'تالار یک'],
            ]),
        })
        self.assertEqual(response.status_code, 302)
        section = ReviewSection.objects.get(category='اپتیک', kind='oral')
        self.assertFalse(section.is_open)
        assignment = Assignment.objects.get(paper__code='S-10', reviewer=self.reviewer)
        self.client.force_login(self.reviewer)
        self.assertNotContains(self.client.get(reverse('reviews:oral_list')), 'S-10')
        self.assertNotContains(self.client.get(reverse('reviewer:dashboard')), 'S-10')
        for url in (reverse('reviews:oral_detail', args=[assignment.pk]),
                    reverse('reviews:paper_download', args=[assignment.pk]),
                    reverse('reviews:print', args=[assignment.pk])):
            self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(reverse('reviews:oral_detail', args=[assignment.pk]),
                                          {'action': 'draft'}).status_code, 404)
        section.is_open = True
        section.save(update_fields=['is_open'])
        self.assertContains(self.client.get(reverse('reviews:oral_list')), 'جستجوی نور')
        self.assertEqual(self.client.get(reverse('reviews:oral_detail', args=[assignment.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse('reviews:paper_download', args=[assignment.pk])).status_code, 200)
        self.assertNotContains(self.client.get(reverse('reviews:poster_list')), 'S-10')

    def test_closed_kind_only_hides_its_own_papers_and_admin_can_toggle(self):
        self.reviewer.review_field = 'اپتیک'
        self.reviewer.save(update_fields=['review_field'])
        oral = assign(self.reviewer, make_paper('OR-17', kind='oral', field='اپتیک'))
        poster = assign(self.reviewer, make_paper('PO-17', kind='poster', field='اپتیک'))
        section = ReviewSection.objects.create(category='اپتیک', kind='oral', is_open=False)
        self.client.force_login(self.reviewer)
        self.assertNotContains(self.client.get(reverse('reviews:oral_list')), 'OR-17')
        self.assertContains(self.client.get(reverse('reviews:poster_list')), 'PO-17')
        self.assertEqual(self.client.get(reverse('reviews:oral_detail', args=[oral.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse('reviews:poster_detail', args=[poster.pk])).status_code, 200)
        self.client.force_login(self.admin)
        url = reverse('reviewer_admin:reviews_reviewsection_change', args=[section.pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.client.post(url, {'category': 'اپتیک', 'kind': 'oral', 'is_open': 'on', '_save': 'Save'})
        section.refresh_from_db()
        self.assertTrue(section.is_open)

    def test_poster_form_uses_poster_wording_not_oral_publishability(self):
        poster = assign(self.reviewer, make_paper('POST-1', kind='poster'))
        self.client.force_login(self.reviewer)
        response = self.client.get(reverse('reviews:poster_detail', args=[poster.pk]))
        self.assertContains(response, 'مناسب برای پیشنهاد انتشار در مجله، بدون نیاز به اصلاحات اساسی')
        self.assertNotContains(response, 'مناسب برای دعوت به ارسال مقاله کامل و ورود به فرایند داوری مجله')

    def test_unprivileged_users_cannot_change_section(self):
        section = ReviewSection.objects.create(category='اپتیک', kind='oral')
        for actor in (self.reviewer, User.objects.create_user('section-student', role=User.Roles.STUDENT)):
            self.client.force_login(actor)
            response = self.client.post(reverse('reviewer_admin:reviews_reviewsection_change', args=[section.pk]),
                                        {'category': 'اپتیک', 'kind': 'oral', 'is_open': 'on'})
            self.assertNotEqual(response.status_code, 200)
            section.refresh_from_db()
            self.assertFalse(section.is_open)

    def test_reviewer_can_search_each_csv_field_without_seeing_other_branch(self):
        self.reviewer.review_field = 'نور'
        self.reviewer.save(update_fields=['review_field'])
        target = make_paper('S-21', kind='oral', field='نور')
        target.title = 'عنوان پژوهش یکتا'
        target.presenter_name = 'سخنران یکتا'
        target.corresponding_author = 'نویسنده یکتا'
        target.session_hall = 'سالن یکتا'
        target.save()
        other = make_paper('S-22', kind='oral', field='نور')
        other.title = 'مقاله دوم'
        other.save()
        foreign = make_paper('S-23', kind='oral', field='سایر')
        foreign.title = 'موضوع محرمانه'
        foreign.save()
        assign(self.reviewer, target)
        assign(self.reviewer, other)
        Assignment.objects.create(reviewer=self.reviewer, paper=foreign)
        self.client.force_login(self.reviewer)
        url = reverse('reviews:oral_list')
        for field, value in [('code', 'S-21'), ('title', 'پژوهش یکتا'),
                             ('presenter', 'سخنران یکتا'), ('author', 'نویسنده یکتا'),
                             ('field', 'نور'), ('hall', 'سالن یکتا')]:
            response = self.client.get(url, {field: value})
            self.assertContains(response, 'عنوان پژوهش یکتا')
            self.assertNotContains(response, 'موضوع محرمانه')
            if field != 'field':
                self.assertNotContains(response, 'مقاله دوم')
        self.assertNotContains(self.client.get(url, {'q': 'محرمانه'}), 'موضوع محرمانه')
        self.assertNotContains(self.client.get(url, {'field': 'سایر'}), 'S-23')
        self.assertContains(self.client.get(url, {'q': 'پژوهش'}), 'عنوان پژوهش یکتا')


class AllReviewsExportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.admin = make_staff_admin('all-admin', User.Roles.REVIEWER_ADMIN, 'reviewer_admins')
        cls.reviewer = make_reviewer('all-reviewer')
        cls.assignment = assign(cls.reviewer, make_paper('ALL-1', kind='oral', field='لیزر'))
        cls.review = Review.objects.create(assignment=cls.assignment, strengths='نتیجه خوب', notes='توضیح کامل')

    def test_admin_sees_individual_reviews_and_downloads_full_csv(self):
        self.client.force_login(self.admin)
        url = reverse('reviewer_admin:reviews_review_all_reviews')
        response = self.client.get(url)
        self.assertContains(response, 'ALL-1')
        self.assertContains(response, 'نتیجه خوب')
        self.assertContains(response, reverse('reviews:print', args=[self.assignment.pk]))
        csv_response = self.client.get(url, {'export': 'csv'})
        self.assertEqual(csv_response.status_code, 200)
        rows = list(csv.reader(io.StringIO(csv_response.content.decode('utf-8-sig'))))
        self.assertEqual(len(rows), 2)
        self.assertIn('نقاط قوت', rows[0])
        self.assertIn('توضیحات تکمیلی', rows[0])
        self.assertIn('نوآوری و اصالت علمی پژوهش', rows[0])
        self.assertIn('ALL-1', rows[1])
        self.assertIn('نتیجه خوب', rows[1])
        self.assertIn('توضیح کامل', rows[1])
        xlsx = self.client.get(url, {'export': 'xlsx'})
        self.assertEqual(xlsx.status_code, 200)
        self.assertTrue(xlsx.content.startswith(b'PK'))

    def test_only_admin_can_export_and_filter(self):
        url = reverse('reviewer_admin:reviews_review_all_reviews')
        for actor in (self.reviewer, User.objects.create_user('all-student', role=User.Roles.STUDENT)):
            self.client.force_login(actor)
            self.assertNotEqual(self.client.get(url, {'export': 'csv'}).status_code, 200)
        self.client.force_login(self.admin)
        self.assertNotContains(self.client.get(url, {'kind': 'poster'}), 'ALL-1')
        self.assertNotContains(self.client.get(url, {'field': 'پلاسما'}), 'ALL-1')
        self.assertContains(self.client.get(url, {'field': 'لیزر'}), 'ALL-1')
