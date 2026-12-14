import tempfile
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image

from content.models import ProgramBlock, YaldaSection, YaldaWinner
from tests.helpers import PASSWORD, make_staff_admin, make_user, seed


def picture():
    buf = BytesIO()
    Image.new('RGB', (16, 12), 'navy').save(buf, 'PNG')
    return SimpleUploadedFile('banner.png', buf.getvalue(), 'image/png')


class YaldaCmsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.creator = make_staff_admin('editor-y', 'creator_admin', 'creator_admins')
        cls.manager = make_staff_admin('manager-y', 'student_admin', 'student_admins')
        cls.event = ProgramBlock.objects.get(slot='yalda')
        cls.section = YaldaSection.objects.get(key='golden')

    def test_roles_and_sections(self):
        self.assertEqual(list(YaldaSection.objects.values_list('key', flat=True)),
                         ['golden', 'yalda', 'chess', 'innovation'])
        self.client.force_login(self.creator)
        url = '/creator/admin/content/yaldasection/'
        self.assertContains(self.client.get(url), self.section.title)
        self.assertEqual(self.client.get(url + 'add/').status_code, 403)
        self.assertFalse(self.creator.has_perm('content.change_yaldavote'))
        self.assertFalse(self.creator.has_perm('content.view_yaldasignup'))
        self.assertTrue(self.manager.has_perm('content.view_yaldasignup'))
        self.assertFalse(self.manager.has_perm('content.change_yaldasection'))
        self.assertEqual(self.client.get(f'{url}{self.section.pk}/change/').status_code, 200)

    def test_login_returns_to_shared_work(self):
        make_user('viewer', 'student')
        work = '/quantum-yalda/golden/gallery/65ef80c3-c341-4321-9581-7df644204bbb/'
        for target, expected in [(work, work), ('/quantum-yalda/../creator/', '/student/')]:
            self.client.logout()
            response = self.client.post('/student/login/', {
                'username': 'viewer', 'password': PASSWORD, 'next': target,
            })
            self.assertEqual(response.url, expected)

    def test_media_follows_publication(self):
        with tempfile.TemporaryDirectory() as tmp, override_settings(MEDIA_ROOT=tmp):
            self.event.is_published = True
            self.event.yalda_mobile = picture()
            self.event.save()
            self.section.poster = picture()
            self.section.background = picture()
            self.section.save()
            winner = YaldaWinner.objects.create(section=self.section, rank=1, name='برگزیدهٔ تست', background=picture())
            urls = [self.section.poster.url, self.section.background.url, winner.background.url]
            for path in [*urls, self.event.yalda_mobile.url]:
                self.assertEqual(self.client.get(path).status_code, 200)
            page = self.client.get('/quantum-yalda/')
            self.assertContains(page, self.section.title)
            self.assertContains(page, self.event.yalda_mobile.url)
            self.assertContains(page, self.section.poster.url)
            self.assertContains(page, self.section.background.url)
            self.assertContains(page, winner.name)
            self.section.is_published = False
            self.section.save()
            for path in urls:
                self.assertEqual(self.client.get(path).status_code, 404)
            self.assertNotContains(self.client.get('/quantum-yalda/'), winner.name)
            self.event.is_published = False
            self.event.save()
            self.assertEqual(self.client.get(self.event.yalda_mobile.url).status_code, 404)
