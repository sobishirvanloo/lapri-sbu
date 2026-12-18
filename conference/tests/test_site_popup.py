"""Site-wide announcement modal: moderation, visibility and safety."""
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from datetime import timedelta

from accounts.models import User
from content.models import SitePopup
from tests.helpers import make_staff_admin, make_student, seed


class SitePopupTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.creator = make_staff_admin('popup-editor', 'creator_admin', 'creator_admins')
        cls.student = make_student('popup-reader')
        cls.root = User.objects.create_superuser('popup-root', password=None)

    def test_published_popup_appears_on_public_and_student_pages_only_when_active(self):
        notice = SitePopup.objects.create(title='اطلاعیه ویژه', body='متن اطلاعیه', is_active=True)
        for page in (reverse('content:home'), reverse('student:dashboard')):
            if page.startswith('/student/'):
                self.client.force_login(self.student)
            response = self.client.get(page)
            self.assertContains(response, 'اطلاعیه ویژه')
            self.assertContains(response, 'id="site-popup"')
            self.assertContains(response, f'data-popup-key="{notice.pk}:')
            self.client.logout()
        notice.is_active = False
        notice.save()
        self.assertNotContains(self.client.get(reverse('content:home')), 'id="site-popup"')

    def test_expired_future_and_audience_controls(self):
        now = timezone.now()
        notice = SitePopup.objects.create(title='مخصوص اعضا', body='سلام', is_active=True,
                                          audience='authenticated', starts_at=now + timedelta(hours=1))
        self.assertNotContains(self.client.get('/'), 'مخصوص اعضا')
        notice.starts_at = now - timedelta(hours=1)
        notice.save()
        self.assertNotContains(self.client.get('/'), 'مخصوص اعضا')
        self.client.force_login(self.student)
        self.assertContains(self.client.get('/student/'), 'مخصوص اعضا')
        notice.ends_at = now - timedelta(seconds=1)
        notice.save()
        self.assertNotContains(self.client.get('/student/'), 'مخصوص اعضا')

    def test_creator_and_superadmin_can_edit_but_student_cannot(self):
        listing = reverse('creator_admin:content_sitepopup_changelist')
        add = reverse('creator_admin:content_sitepopup_add')
        self.client.force_login(self.student)
        self.assertNotEqual(self.client.get(listing).status_code, 200)
        self.assertNotEqual(self.client.get(add).status_code, 200)
        for actor in (self.creator, self.root):
            self.client.force_login(actor)
            self.assertEqual(self.client.get(listing).status_code, 200)
            self.assertEqual(self.client.get(add).status_code, 200)

    def test_unsafe_link_and_invalid_date_order_rejected(self):
        popup = SitePopup(title='تست', body='آزمایش', button_url='javascript:alert(1)',
                          starts_at=timezone.now(), ends_at=timezone.now() - timedelta(days=1))
        with self.assertRaises(Exception):
            popup.full_clean()

    def test_malformed_link_reports_validation_error_instead_of_crashing(self):
        popup = SitePopup(title='تست', body='آزمایش', button_label='دیدن',
                          button_url='https://[invalid')
        with self.assertRaises(ValidationError):
            popup.full_clean()

    def test_admin_can_publish_and_edit_appearance_and_content(self):
        self.client.force_login(self.creator)
        add = reverse('creator_admin:content_sitepopup_add')
        data = {
            'title': 'اطلاعیه ثبت‌نام', 'eyebrow': 'خبر مهم', 'body': 'متن آزمایشی',
            'button_label': 'جزئیات', 'button_url': '/student/', 'dismiss_label': 'بعداً',
            'audience': 'all', 'priority': 4, 'width': 'wide',
            'background_color': '#112233', 'text_color': '#ffffff',
            'accent_color': '#ffcc00', 'blur_pixels': 12, 'is_active': 'on',
            '_save': 'Save',
        }
        self.assertEqual(self.client.post(add, data).status_code, 302)
        notice = SitePopup.objects.get(title='اطلاعیه ثبت‌نام')
        self.assertEqual(notice.background_color, '#112233')
        self.assertEqual(notice.blur_pixels, 12)
        page = self.client.get(reverse('content:home'))
        self.assertContains(page, '--popup-bg:#112233')
        self.assertContains(page, 'href="/student/"')
        previous = notice.version
        change = reverse('creator_admin:content_sitepopup_change', args=[notice.pk])
        self.assertEqual(self.client.post(change, {**data, 'title': 'ویرایش اطلاعیه'}).status_code, 302)
        notice.refresh_from_db()
        self.assertNotEqual(notice.version, previous)
        self.assertContains(self.client.get('/'), 'ویرایش اطلاعیه')

    def test_admin_rejects_script_link_and_bad_color(self):
        self.client.force_login(self.creator)
        add = reverse('creator_admin:content_sitepopup_add')
        response = self.client.post(add, {
            'title': 'ناامن', 'body': 'متن', 'button_label': 'بازکردن',
            'button_url': 'javascript:alert(1)', 'dismiss_label': 'بستن',
            'audience': 'all', 'width': 'normal', 'priority': 0,
            'background_color': 'red;position:fixed', 'text_color': '#ffffff',
            'accent_color': '#ffcc00', 'blur_pixels': 8, 'is_active': 'on',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(SitePopup.objects.exists())

    def test_content_is_escaped_not_rendered_as_html(self):
        SitePopup.objects.create(title='<script>bad()</script>', body='<img src=x onerror=alert(1)>',
                                 is_active=True)
        page = self.client.get('/')
        self.assertContains(page, '&lt;script&gt;bad()&lt;/script&gt;')
        self.assertNotContains(page, '<img src=x onerror=alert(1)>')
