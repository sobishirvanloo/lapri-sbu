import tempfile
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image

from content.models import (
    ImportantDate,
    Page,
    ProgramBlock,
    SiteFile,
    SiteSettings,
    Topic,
)
from tests.helpers import make_staff_admin, seed


class ProgramTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.editor = make_staff_admin('editor', 'creator_admin', 'creator_admins')

    def test_public_sections(self):
        home = self.client.get('/')
        for target in ('#program', '#schedule', '/committee/', '/quantum-yalda/'):
            self.assertContains(home, f'href="{target}"')
        self.assertContains(home, 'class="day-poster', count=2)
        self.assertContains(home, 'class="session-slide', count=3)
        committee = self.client.get('/committee/')
        for name in ('علمی', 'اجرایی', 'دانشجویی'):
            self.assertContains(committee, f'کمیتهٔ {name}')
        self.assertContains(self.client.get('/quantum-yalda/'), 'یلدای کوانتومی')
        ProgramBlock.objects.filter(slot='yalda').update(is_published=True, body='شرح ویژهٔ یلدا')
        self.assertContains(self.client.get('/quantum-yalda/'), 'شرح ویژهٔ یلدا')

    def test_grouped_events_and_drafts(self):
        for kind in ('general', 'oral', 'poster'):
            ImportantDate.objects.create(category=kind, title='event-' + kind)
        ImportantDate.objects.create(title='deadline-only')
        ImportantDate.objects.create(category='oral', title='draft-only', is_published=False)
        html = self.client.get('/').content.decode()
        self.assertNotIn('draft-only', html)
        for kind in ('general', 'oral', 'poster'):
            slide = html.split(f'data-category="{kind}"')[1].split('</article>')[0]
            self.assertIn('event-' + kind, slide)
            self.assertEqual(slide.count('event-'), 1)
            self.assertNotIn('deadline-only', slide)
        self.assertIn('deadline-only', html)

    def test_editor_background_and_publication(self):
        self.client.force_login(self.editor)
        day = ProgramBlock.objects.get(slot='day1')
        url = f'/creator/admin/content/programblock/{day.pk}/change/'
        data = {'title': 'پوستر نخست', 'body': 'شرح برنامه', 'is_published': 'on'}
        with tempfile.TemporaryDirectory() as root, override_settings(MEDIA_ROOT=root):
            bad = SimpleUploadedFile('wrong.jpg', b'not an image')
            self.assertContains(self.client.post(url, {**data, 'background': bad}), 'errorlist')
            stream = BytesIO()
            Image.new('RGB', (32, 32)).save(stream, 'PNG')
            upload = SimpleUploadedFile('day.png', stream.getvalue(), 'image/png')
            self.assertEqual(self.client.post(url, {**data, 'background': upload}).status_code, 302)
            day.refresh_from_db()
            self.client.logout()
            self.assertContains(self.client.get('/'), day.background.url)
            self.assertContains(self.client.get('/'), 'شرح برنامه')
            self.assertEqual(self.client.get(day.background.url).status_code, 200)
            day.is_published = False
            day.save()
            self.assertNotContains(self.client.get('/'), 'شرح برنامه')
            self.assertEqual(self.client.get(day.background.url).status_code, 404)
            day.background.storage.delete(day.background.name)
            self.client.force_login(self.editor)
            self.assertContains(self.client.post(url, data), 'فایل تصویر معتبر نیست.')

    def test_background_forms(self):
        self.client.force_login(self.editor)
        for model in (ImportantDate, Topic, Page, SiteFile, SiteSettings):
            suffix = '1/change' if model is SiteSettings else 'add'
            SiteSettings.load()
            response = self.client.get(f'/creator/admin/content/{model._meta.model_name}/{suffix}/')
            self.assertContains(response, 'name="background"')

    def test_day_program_items_and_poster_image(self):
        from content.models import DayProgramItem

        self.client.force_login(self.editor)
        resp = self.client.post(
            '/creator/admin/content/dayprogramitem/add/',
            {
                'day': 'day1',
                'time_text': '۰۹:۰۰ تا ۱۰:۳۰',
                'title': 'افتتاحیه و سخنرانی کلیدی',
                'detail': 'تالار ابوریحان',
                'order': 1,
                'is_published': 'on',
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.client.logout()

        home = self.client.get('/')
        self.assertContains(home, 'day-table')
        self.assertContains(home, '۰۹:۰۰ تا ۱۰:۳۰')
        self.assertContains(home, 'افتتاحیه و سخنرانی کلیدی')
        self.assertContains(home, 'تالار ابوریحان')

        with tempfile.TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            stream = BytesIO()
            Image.new('RGB', (400, 800)).save(stream, 'PNG')
            day1 = ProgramBlock.objects.get(slot='day1')
            day1.is_published = True
            day1.poster_image = SimpleUploadedFile('poster.png', stream.getvalue(), 'image/png')
            day1.save()
            home_with_img = self.client.get('/')
            self.assertContains(home_with_img, 'day-program-image')
            self.assertContains(home_with_img, day1.poster_image.url)
            self.assertNotContains(home_with_img, 'افتتاحیه و سخنرانی کلیدی')
            day1.poster_image.storage.delete(day1.poster_image.name)
