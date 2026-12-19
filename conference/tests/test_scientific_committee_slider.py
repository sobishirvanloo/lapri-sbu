"""Editable scientific committee slider and program heading on the landing page."""
import tempfile
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from accounts.models import User
from content.models import DayProgramItem, ScientificCommitteeMember, SiteSettings, TextGroup
from tests.helpers import make_staff_admin, seed


class ScientificCommitteeSliderTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.creator = make_staff_admin('slider-creator', User.Roles.CREATOR_ADMIN, 'creator_admins')
        cls.other = make_staff_admin('slider-student', User.Roles.STUDENT_ADMIN, 'student_admins')

    def test_home_replaces_old_schedule_and_dates_and_shows_editable_title(self):
        DayProgramItem.objects.create(day='day1', time_text='۹:۰۰', title='ارائهٔ نمونه', detail='دکتر آزمون')
        settings = SiteSettings.load()
        settings.committee_title = 'دبیران علمی همایش'
        settings.save()
        ScientificCommitteeMember.objects.create(name='عضو دوم', role_title='دبیر علمی', order=20)
        ScientificCommitteeMember.objects.create(name='عضو اول', affiliation='دانشگاه نمونه', order=10)
        ScientificCommitteeMember.objects.create(name='مخفی', is_published=False)
        response = self.client.get('/')
        self.assertContains(response, 'دبیران علمی همایش')
        self.assertContains(response, 'عضو اول')
        self.assertContains(response, 'عضو دوم')
        self.assertNotContains(response, 'مخفی')
        html = response.content.decode()
        self.assertLess(html.index('عضو اول'), html.index('عضو دوم'))
        self.assertNotIn('id="dates"', html)
        self.assertNotIn('id="schedule"', html)
        self.assertNotIn('href="#schedule"', html)
        self.assertNotIn('href="#dates"', html)
        self.assertIn('id="scientific-committee"', html)
        self.assertIn('سخنران</th>', html)
        self.assertNotIn('توضیحات / سالن', html)

    def test_creator_changes_program_column_label_and_can_manage_slide_count(self):
        self.client.force_login(self.creator)
        home = TextGroup.objects.get(area='home_page')
        response = self.client.get(reverse('creator_admin:content_textgroup_change', args=[home.pk]))
        self.assertContains(response, 'name="copy_program_detail_heading"')
        home.overrides['program_detail_heading'] = 'ارائه‌دهنده'
        home.save()
        DayProgramItem.objects.create(day='day1', time_text='۱۰', title='مقاله')
        self.assertContains(self.client.get('/'), 'ارائه‌دهنده</th>')
        add_url = reverse('creator_admin:content_scientificcommitteemember_add')
        self.assertEqual(self.client.get(add_url).status_code, 200)
        response = self.client.post(add_url, {
            'name': 'عضو آزمایشی', 'role_title': 'رئیس کمیته', 'affiliation': 'دانشگاه',
            'description': 'حوزه پژوهشی', 'order': 1, 'is_published': 'on', '_save': '1',
        })
        self.assertEqual(response.status_code, 302)
        member = ScientificCommitteeMember.objects.get(name='عضو آزمایشی')
        self.assertContains(self.client.get('/'), 'عضو آزمایشی')
        self.assertEqual(self.client.post(reverse('creator_admin:content_scientificcommitteemember_delete', args=[member.pk]), {'post': 'yes'}).status_code, 302)
        self.assertNotContains(self.client.get('/'), 'عضو آزمایشی')

    def test_slide_photos_only_public_after_publishing(self):
        buffer = BytesIO()
        Image.new('RGB', (40, 40), 'blue').save(buffer, 'PNG')
        with tempfile.TemporaryDirectory() as media:
            with override_settings(MEDIA_ROOT=media):
                member = ScientificCommitteeMember.objects.create(name='با تصویر', is_published=False)
                member.photo.save('portrait.png', SimpleUploadedFile('portrait.png', buffer.getvalue(), content_type='image/png'))
                url = member.photo.url
                self.assertEqual(self.client.get(url).status_code, 404)
                self.assertNotContains(self.client.get('/'), 'با تصویر')
                member.is_published = True
                member.save()
                self.assertContains(self.client.get('/'), url)
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_creator_edits_section_title_in_site_settings(self):
        self.client.force_login(self.creator)
        settings = SiteSettings.load()
        url = reverse('creator_admin:content_sitesettings_change', args=[settings.pk])
        page = self.client.get(url)
        self.assertContains(page, 'name="committee_title"')
        form = page.context['adminform'].form
        values = {field: form[field].value() or '' for field in form.fields if field != 'background'}
        values['committee_title'] = 'اعضای شورای علمی'
        response = self.client.post(url, {**values, '_save': '1'})
        self.assertEqual(response.status_code, 302)
        self.assertContains(self.client.get('/'), 'اعضای شورای علمی')

    def test_student_manager_cannot_edit_committee(self):
        self.client.force_login(self.other)
        self.assertNotEqual(self.client.get(reverse('creator_admin:content_scientificcommitteemember_add')).status_code, 200)
