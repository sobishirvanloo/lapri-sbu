from django.test import TestCase
from django.utils.html import escape

from accounts.models import User
from content.models import ProgramBlock, TextGroup, YaldaField, YaldaSection
from tests.helpers import make_staff_admin, seed


def override_copy(area, **words):
    from content.models import TextGroup

    TextGroup.objects.update_or_create(area=area, defaults={'overrides': words})


class YaldaCopyTests(TestCase):
    def test_default_copy(self):
        page = self.client.get('/quantum-yalda/')
        for text in ('انجمن علمی فیزیک و فناوری‌های کوانتومی', 'ورود به مسابقات و رأی‌گیری',
                     'پوستر رسمی مسابقه فوتون طلایی', 'پوستر رسمی مسابقه فوتون یلدایی',
                     'Opto-Mouse Maze Top 3', 'Final Top 3 Winners'):
            self.assertContains(page, text)
        self.assertContains(page, 'data-image-error="تصویر باید JPG، PNG یا WebP و حداکثر ۴ مگابایت باشد."', count=2)
        self.assertContains(self.client.get('/quantum-yalda/gallery/'), 'اثری برای نمایش وجود ندارد.')
        chess = self.client.get('/quantum-yalda/opto-mouse-maze/')
        self.assertNotContains(chess, '╱╲ آینه چرخان')
        self.assertContains(chess, 'data-mirror-label="تغییر زاویه آینه"')

    def test_banner_removal_and_editor_precedence(self):
        override_copy('festival', subtitle='', body='', title='A <banner>', cta='Click & go')
        page = self.client.get('/quantum-yalda/')
        self.assertContains(page, 'A &lt;banner&gt;')
        self.assertContains(page, 'Click &amp; go')
        self.assertNotContains(page, 'انجمن علمی فیزیک')
        self.assertNotContains(page, 'در بلندترین شب سال')
        self.assertNotContains(page, 'bg-[#001D3D]/90 border')
        ProgramBlock.objects.filter(slot='yalda').update(title='Original', subtitle='By <editor>', body='1\n2')
        page = self.client.get('/quantum-yalda/')
        self.assertContains(page, 'Original')
        self.assertContains(page, 'By &lt;editor&gt;')
        self.assertContains(page, '1<br>2')
        self.assertNotContains(page, 'A &lt;banner&gt;')

    def test_independent_photo_copy_rankings_and_publication(self):
        override_copy('golden', poster_title='First poster', leaders_badge='', login_prompt='First prompt',
                      invalid_image='First error', tab='First tab')
        override_copy('yalda', poster_title='Second poster', leaders_badge='Second badge', tab='Second tab')
        override_copy('innovation', leaders_badge='', rank_first='Winning team')
        section = YaldaSection.objects.get(key='innovation')
        section.winners.create(rank=1, name='A & B', detail='Real result')
        page = self.client.get('/quantum-yalda/')
        for text in ('First poster', 'Second poster', 'First prompt', 'Second badge', 'Winning team',
                     'A &amp; B', 'Real result'):
            self.assertContains(page, text, count=1)
        self.assertNotContains(page, 'Top 3 Leaderboard')
        self.assertNotContains(page, 'Final Top 3 Winners')
        self.assertContains(page, 'border award-border-40 text-[11px]', count=1)
        YaldaSection.objects.filter(key='golden').update(is_published=False)
        page = self.client.get('/quantum-yalda/')
        self.assertNotContains(page, 'First poster')
        self.assertNotContains(page, 'First error')
        gallery = self.client.get('/quantum-yalda/gallery/')
        self.assertNotContains(gallery, 'First tab')
        self.assertContains(gallery, 'Second tab')

    def test_board_and_gallery_use_escaped_local_copy(self):
        unsafe = '\"><script>alert(1)</script>'
        override_copy('board', mirror_label=unsafe, hit='Target reached', legend_target='')
        override_copy('chess', login_prompt='Sign in for chess')
        override_copy('gallery', empty='No results', search_hint=unsafe)
        chess = self.client.get('/quantum-yalda/opto-mouse-maze/')
        self.assertContains(chess, f'data-mirror-label="{escape(unsafe)}"')
        self.assertContains(chess, 'Target reached')
        self.assertContains(chess, 'Sign in for chess')
        self.assertNotContains(chess, '◎ هدف کوانتومی')
        self.assertNotContains(chess, unsafe)
        gallery = self.client.get('/quantum-yalda/gallery/')
        self.assertContains(gallery, f'placeholder="{escape(unsafe)}"')
        self.assertContains(gallery, 'No results')
        self.assertNotContains(gallery, 'Target reached')
        self.assertNotContains(gallery, unsafe)


class CreatorAdminFullEditTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.creator = make_staff_admin('creator-full', User.Roles.CREATOR_ADMIN, 'creator_admins')

    def setUp(self):
        self.client.force_login(self.creator)

    def test_creator_can_edit_and_clear_textgroups_for_yalda_and_home(self):
        changelist = self.client.get('/creator/admin/content/textgroup/')
        self.assertEqual(changelist.status_code, 200)
        festival = TextGroup.objects.get(area='festival')
        change_page = self.client.get(f'/creator/admin/content/textgroup/{festival.pk}/change/')
        self.assertEqual(change_page.status_code, 200)
        self.assertContains(change_page, 'name="copy_title"')
        self.assertContains(change_page, 'name="copy_cta"')
        resp = self.client.post(f'/creator/admin/content/textgroup/{festival.pk}/change/', {
            'copy_page_title': 'یلدای جدید',
            'copy_subtitle': '',
            'copy_title': 'عنوان تازه یلدا',
            'copy_body': 'توضیح تازه',
            'copy_cta': 'ورود فوری',
            'copy_unpublished_title': 'یلدا',
            'copy_unpublished': 'به‌زودی',
        })
        self.assertEqual(resp.status_code, 302)
        page = self.client.get('/quantum-yalda/')
        self.assertContains(page, 'عنوان تازه یلدا')
        self.assertContains(page, 'ورود فوری')
        self.assertNotContains(page, 'انجمن علمی فیزیک و فناوری‌های کوانتومی')

        home_group = TextGroup.objects.get(area='home_page')
        resp_home = self.client.post(f'/creator/admin/content/textgroup/{home_group.pk}/change/', {
            'copy_banner_cta': 'ورود ویژه',
            'copy_event_date_label': 'تاریخ',
            'copy_venue_label': 'مکان',
            'copy_program_heading': 'برنامه همایش',
            'copy_program_empty': '',
            'copy_schedule_heading': 'زمان‌ها',
            'copy_schedule_empty': '',
            'copy_people_heading': 'اعضا',
            'copy_files_heading': 'فایل‌ها',
            'copy_contact_kicker': 'تماس',
            'copy_contact_empty': '',
        })
        self.assertEqual(resp_home.status_code, 302)
        home = self.client.get('/')
        self.assertContains(home, 'ورود ویژه')
        self.assertContains(home, 'برنامه همایش')
        self.assertNotContains(home, 'برنامهٔ این روز هنوز منتشر نشده است.')

    def test_creator_can_add_edit_and_delete_custom_yalda_fields_only(self):
        golden = YaldaSection.objects.get(key='golden')
        self.assertEqual(self.client.get('/creator/admin/content/yaldafield/').status_code, 200)
        add_resp = self.client.post('/creator/admin/content/yaldafield/add/', {
            'section': golden.pk,
            'kind': 'text',
            'label': 'کد دانشجویی',
            'placeholder': '401000',
            'help_text': 'اختیاری',
            'choices': '',
            'order': 70,
            'enabled': 'on',
        })
        self.assertEqual(add_resp.status_code, 302)
        custom = YaldaField.objects.get(section=golden, label='کد دانشجویی')
        self.assertContains(self.client.get('/quantum-yalda/'), 'کد دانشجویی')

        # Can delete custom field
        del_resp = self.client.post(f'/creator/admin/content/yaldafield/{custom.pk}/delete/', {'post': 'yes'})
        self.assertEqual(del_resp.status_code, 302)
        self.assertFalse(YaldaField.objects.filter(pk=custom.pk).exists())

        # Cannot delete built-in field
        builtin = YaldaField.objects.get(section=golden, key='title')
        self.assertEqual(self.client.get(f'/creator/admin/content/yaldafield/{builtin.pk}/delete/').status_code, 403)
