from django.test import TestCase
from django.urls import reverse

from content.models import Page
from tests.helpers import make_user


class LandingTests(TestCase):
    def test_public_entry(self):
        page = self.client.get('/')
        for device in ('mobile', 'desktop'):
            self.assertContains(page, f'final_banner_{device}.jpeg')
        for area in ('professor', 'student', 'reviewer'):
            self.assertContains(page, f'href="{reverse(area + ":login")}"')
        self.assertNotContains(page, f'href="{reverse("creator:login")}"')
        for area in ('student', 'reviewer', 'creator'):
            self.assertNotContains(page, f'href="{reverse(area + "_admin:login")}"')
        self.assertNotContains(page, 'id="registration"')
        self.assertNotContains(page, '/register/')
        self.assertNotContains(page, 'method="dialog"')
        self.assertNotContains(page, 'type="password"')
        self.assertNotContains(page, 'cdn.tailwindcss.com')
        self.assertContains(page, 'https://www.google.com/maps/embed')
        self.assertContains(page, 'سبحان شیروانلو')
        self.assertContains(page, 'sobi.shirvanloo@gmail.com')
        self.assertContains(page, 'class="nav-back"')
        self.assertNotContains(page, 'بازگشت به بالا')

    def test_shared_headers_offer_home_and_back_without_arrow(self):
        for path in ('/', '/contact/', '/student/login/', '/professor/login/'):
            with self.subTest(path=path):
                page = self.client.get(path)
                self.assertContains(page, 'href="/">بازگشت به صفحه اصلی</a>')
                self.assertContains(page, 'aria-label="بازگشت به صفحه قبل">بازگشت به صفحه قبل</button>')
                self.assertNotContains(page, 'aria-label="بازگشت به صفحه قبل">→')

        for role, path in (('student', '/student/'), ('professor', '/professor/')):
            with self.subTest(role=role):
                self.client.force_login(make_user('home_' + role, role))
                page = self.client.get(path)
                self.assertEqual(page.status_code, 200)
                self.assertContains(page, 'href="/">بازگشت به صفحه اصلی</a>')
                self.assertContains(page, 'aria-label="بازگشت به صفحه قبل">بازگشت به صفحه قبل</button>')
                self.client.logout()

    def test_admin_header_has_home_link(self):
        admin = make_user('home_admin', 'superadmin', is_staff=True, is_superuser=True)
        self.client.force_login(admin)
        page = self.client.get('/student/admin/')
        self.assertContains(page, 'href="/">بازگشت به صفحه اصلی</a>')

    def test_only_public_people_pages(self):
        person = Page.objects.create(title='گروه علمی', slug='committee', is_published=False, show_in_nav=True)
        self.assertNotContains(self.client.get('/'), '/p/committee/')
        person.is_published = True
        person.save()
        self.assertContains(self.client.get('/'), '/p/committee/')

    def test_dual_access(self):
        self.client.force_login(make_user('faculty', 'reviewer'))
        home = self.client.get('/')
        for area in ('reviewer', 'professor'):
            self.assertContains(home, f'href="/{area}/"')
        self.assertNotContains(home, 'href="/student/admin/"')

    def test_custom_error_templates_load_and_render(self):
        from django.template.loader import get_template

        for code in ('400', '401', '403', '404', '429', '500', '502', '503'):
            tpl = get_template(f'{code}.html')
            rendered = tpl.render({})
            self.assertIn(code, rendered)
            for flag in (
                'ENABLE_LIVE_REDIRECT = false',
                'ENABLE_LIVE_HOME_REDIRECT = false',
                'ENABLE_LIVE_LOGIN_REDIRECT = false',
                'ENABLE_LIVE_RELOAD = false',
                'ENABLE_LIVE_RETRY = false',
            ):
                self.assertNotIn(flag, rendered)
