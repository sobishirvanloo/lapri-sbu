from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.paginator import Page, Paginator
from django.db import IntegrityError, connections, transaction
from django.test import (
    Client,
    TestCase,
    TransactionTestCase,
    override_settings,
    skipUnlessDBFeature,
)
from django.urls import reverse
from PIL import Image

from accounts.models import User
from content.models import ProgramBlock, YaldaSection
from content.yalda_models import YaldaEntry, YaldaSignup, YaldaVote


def url(action, *args):
    return reverse('content:yalda_' + action, args=args)


class YaldaActions(TestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name)
        self.enterContext(override_settings(MEDIA_ROOT=self.root))
        self.event = ProgramBlock.objects.update_or_create(slot='yalda', defaults={'is_published': True})[0]
        for key in ('golden', 'yalda', 'chess', 'innovation'):
            YaldaSection.objects.update_or_create(key=key, defaults={
                'title': key, 'is_published': True, 'submissions_open': True, 'voting_open': True,
            })
        self.section = YaldaSection.objects.get(key='golden')
        self.user = User.objects.create_user('09121111111')
        self.client.force_login(self.user)

    def test_chess_ignores_privileged_fields_and_repeat(self):
        data = {'name': 'Player', 'university': 'School', 'contact': '۰۹۱۲۱۲۳۴۵۶۷', 'level': 'advanced',
                    'role': 'superadmin', 'is_staff': True, 'user': 999}
        for name in ('Player', 'Other'):
            self.assertEqual(self.client.post(url('chess'), {**data, 'name': name}).status_code, 302)
        signup = YaldaSignup.objects.get()
        self.assertEqual((signup.user, signup.name, signup.contact), (self.user, 'Player', '09121234567'))
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_staff)
        self.assertEqual(self.user.role, User.Roles.STUDENT)

    def photo(self, fmt='JPEG'):
        stream = BytesIO()
        metadata = Image.Exif()
        metadata[274] = 6
        metadata[270] = 'private'
        Image.new('RGB', (9, 5), 'red').save(stream, fmt, exif=metadata)
        return SimpleUploadedFile(f'../../untrusted.{fmt}', stream.getvalue() + b'private', 'image/jpeg')

    def upload(self, image, key='golden'):
        return self.client.post(url('upload', key), {'title': 'Prism', 'image': image, 'user': 999})

    def test_gallery_tabs_and_photo_details(self):
        self.user.first_name = 'پریسا'
        self.user.save()
        self.client.post(url('upload', 'golden'), {
            'title': 'Prism', 'image': self.photo(), 'author': 'impersonated',
            'organization': 'گروه اپتیک', 'description': '<نور قرمز>',
        })
        self.upload(self.photo(), 'yalda')
        YaldaEntry.objects.update(moderation_status=YaldaEntry.Moderation.APPROVED)
        first = self.section.entries.get()
        self.client.post(url('vote', 'golden', first.pk))
        gallery = self.client.get('/quantum-yalda/gallery/')
        self.assertEqual(gallery.status_code, 200)
        self.assertEqual(len(gallery.context['entries']), 2)
        self.assertContains(gallery, 'گروه اپتیک')
        self.assertContains(gallery, '&lt;نور قرمز&gt;')
        self.assertContains(gallery, 'پریسا')
        self.assertNotContains(gallery, 'impersonated')
        # Match the card, not the confirmation toast carried over by the POST.
        self.assertContains(gallery, '✓ رأی شما ثبت شد', count=1)
        self.assertContains(gallery, url('work', 'golden', first.pk))
        self.assertNotContains(gallery, url('vote', 'golden', first.pk))
        self.assertEqual(gallery.context['total_votes'], 1)
        self.assertContains(gallery, url('vote', 'yalda', YaldaEntry.objects.get(section__key='yalda').pk))
        self.assertEqual(list(self.client.get(url('gallery'), {'q': 'اپتیک'}).context['entries']), [first])
        self.section.voting_open = False
        self.section.save()
        public = Client().get(url('gallery'))
        self.assertContains(public, 'رأی‌گیری این بخش بسته است.', count=1)
        self.assertNotContains(public, '/vote/')
        self.section.is_published = False
        self.section.save()
        self.assertNotContains(self.client.get('/quantum-yalda/gallery/'), 'گروه اپتیک')
        self.event.is_published = False
        self.event.save()
        self.assertEqual(self.client.get('/quantum-yalda/gallery/').status_code, 404)

    def test_private_reencoded_image_and_owner_deletion(self):
        for fmt in ('JPEG', 'PNG', 'WEBP'):
            with self.subTest(fmt=fmt):
                self.assertEqual(self.upload(self.photo(fmt)).status_code, 302)
                entry = self.section.entries.get(user=self.user)
                self.assertEqual(Client().get(url('image', entry.pk)).status_code, 404)
                entry.moderation_status = YaldaEntry.Moderation.APPROVED
                entry.save(update_fields=['moderation_status'])
                path = Path(entry.image.path)
                self.assertRegex(entry.image.name, r'^yalda/[a-f0-9]{32}\.webp$')
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                self.assertNotIn(b'private', path.read_bytes())
                with Image.open(path) as saved:
                    self.assertEqual((saved.format, saved.size), ('WEBP', (5, 9)))
                    self.assertFalse(saved.getexif())
                public = Client()
                response = public.get(url('image', entry.pk))
                self.assertEqual(response['Content-Type'], 'image/webp')
                self.assertEqual(b''.join(response.streaming_content), path.read_bytes())
                self.assertEqual(public.get('/media/' + entry.image.name).status_code, 404)
                self.upload(self.photo())
                self.assertEqual(list(self.root.rglob('*.webp')), [path])
                delete = url('delete', 'golden', entry.pk)
                public.force_login(User.objects.create_user('other' + fmt))
                self.assertEqual(public.post(delete).status_code, 404)
                self.assertTrue(path.exists())
                with self.captureOnCommitCallbacks(execute=True):
                    self.client.post(delete)
                self.assertFalse(path.exists())
                self.assertEqual(public.get(url('image', entry.pk)).status_code, 404)

    def test_invalid_uploads_leave_no_files(self):
        raw = self.photo().read()
        for name, data in [('bad.jpg', b'not a photo'), ('bad.png', raw), ('bad.jpg', raw[:-40]),
                           ('bad.php', raw), ('bad.jpg', raw.ljust(4194305, b'x'))]:
            self.upload(SimpleUploadedFile(name, data, 'image/jpeg'))
        self.assertFalse(YaldaEntry.objects.exists())
        self.assertFalse(list(self.root.rglob('*.webp')))

    def test_authorization_publication_and_post_only(self):
        action = url('upload', 'golden')
        self.assertEqual(Client().post(action).status_code, 302)
        self.assertEqual(self.client.get(action).status_code, 405)
        self.assertEqual(Client(enforce_csrf_checks=True).post(action).status_code, 403)
        for i, flags in enumerate([{'is_staff': True}, {'role': 'creator_admin'}, {'role': 'photo_moderator', 'is_staff': True}]):
            self.client.force_login(User.objects.create_user('staff' + str(i), **flags))
            self.assertEqual(self.upload(self.photo()).status_code, 403)
            self.assertEqual(self.client.post(url('chess')).status_code, 403)
        superuser = User.objects.create_superuser('yalda_super', password=None)
        self.client.force_login(superuser)
        self.assertEqual(self.client.post(url('chess')).status_code, 403)
        self.client.force_login(self.user)
        self.section.submissions_open = False
        self.section.save()
        self.upload(self.photo())
        self.assertFalse(YaldaEntry.objects.exists())
        self.upload(self.photo(), 'yalda')
        entry = YaldaEntry.objects.get()
        self.assertEqual(self.client.get(url('work', 'golden', entry.pk)).status_code, 404)
        entry.is_visible = False
        entry.save()
        self.assertEqual(self.client.get(url('image', entry.pk)).status_code, 404)
        self.assertEqual(self.client.post(url('vote', 'yalda', entry.pk)).status_code, 404)
        self.event.is_published = False
        self.event.save()
        self.assertEqual(self.client.get(url('gallery', 'golden')).status_code, 404)
        self.assertEqual(self.client.get(url('chess')).status_code, 404)
        self.assertEqual(self.client.get(reverse('content:yalda')).context['sections'], [])

    def test_superuser_can_credit_a_different_photographer_per_photo(self):
        admin = User.objects.create_superuser('photo_admin', password=None, first_name='نام مدیر', last_name='مدیری')
        self.client.force_login(admin)
        landing = self.client.get(reverse('content:yalda'))
        for key in ('golden', 'yalda'):
            self.assertRegex(landing.content.decode(), f'id="{key}-author-input" name="author" type="text"')
        for key, name in [('golden', 'پریا نوری'), ('golden', 'علی نیک‌پی'), ('yalda', 'سحر نیلی')]:
            with self.subTest(key=key, name=name):
                response = self.client.post(url('upload', key), {
                    'title': f'اثر {name[0]}', 'image': self.photo(), 'author': f'  {name}  ', 'user': self.user.pk,
                })
                self.assertEqual(response.status_code, 302)
                entry = YaldaEntry.objects.get(section__key=key, title=f'اثر {name[0]}')
                self.assertEqual((entry.user, entry.display_name, entry.answers), (admin, name, {}))
                self.assertEqual(entry.moderation_status, YaldaEntry.Moderation.APPROVED)
                gallery = Client().get(url('work', key, entry.pk))
                self.assertContains(gallery, f'data-author>{name}</span>')
                self.assertNotContains(gallery, 'نام مدیر')
        admin.refresh_from_db()
        self.assertEqual(admin.get_full_name(), 'نام مدیر مدیری')
        entries_page = self.client.get(reverse('content:yalda'))
        for name in ('پریا نوری', 'علی نیک‌پی', 'سحر نیلی'):
            self.assertContains(entries_page, name)

    def test_photo_credit_is_optional_and_respects_field_settings(self):
        admin = User.objects.create_superuser('optional_credit', password=None, first_name='رضا', last_name='نوری')
        self.client.force_login(admin)
        self.client.post(url('upload', 'golden'), {'title': 'بلند', 'image': self.photo(), 'author': 'ن' * 151})
        self.assertFalse(self.section.entries.exists())
        self.client.post(url('upload', 'golden'), {'title': 'خالی', 'image': self.photo(), 'author': '   '})
        self.assertEqual(self.section.entries.get().display_name, admin.get_full_name())
        self.section.form_fields.filter(key='author').update(enabled=False)
        self.assertNotContains(self.client.get(reverse('content:yalda')), 'id="golden-author-input"')
        self.client.post(url('upload', 'golden'), {'title': 'پنهان', 'image': self.photo(), 'author': 'نام دیگر'})
        self.assertEqual(self.section.entries.get(title='پنهان').author_name, '')

    def test_photo_credit_rechecks_privileges_before_saving(self):
        from content.yalda import _lock_with_actor

        admin = User.objects.create_superuser('former_admin', password=None, first_name='رضا')
        self.client.force_login(admin)

        def demote_then_lock(user, section, **kwargs):
            User.objects.filter(pk=user.pk).update(is_superuser=False, is_staff=False, role=User.Roles.STUDENT)
            return _lock_with_actor(user, section, **kwargs)

        with patch('content.yalda._lock_with_actor', side_effect=demote_then_lock):
            self.client.post(url('upload', 'golden'), {'title': 'نور', 'image': self.photo(), 'author': 'نام دیگر'})
        entry = self.section.entries.get()
        self.assertEqual((entry.author_name, entry.display_name), ('', 'رضا'))
        self.assertEqual(entry.moderation_status, YaldaEntry.Moderation.PENDING)

    def test_gallery_search_and_leaders_use_the_photographer_not_the_admin(self):
        from content.yalda import _leader_avatar_url

        admin = User.objects.create_superuser('credit_owner', password=None, first_name='مدیرخصوصی')
        admin.avatar.save('profile.webp', self.photo('WEBP'))
        self.client.force_login(admin)
        self.client.post(url('upload', 'golden'), {
            'title': 'نور سفید', 'image': self.photo(), 'author': 'فرزانه نوری',
        })
        entry = self.section.entries.get()
        YaldaVote.objects.create(user=self.user, section=self.section, entry=entry, slot=1)
        public = Client()
        for query, expected in [('فرزانه نوری', [entry]), ('نوری', [entry]), ('مدیرخصوصی', [])]:
            with self.subTest(query=query):
                page = public.get(url('gallery', 'golden'), {'q': query})
                self.assertEqual(list(page.context['entries']), expected)
        leaders = public.get(reverse('content:yalda'))
        self.assertContains(leaders, 'فرزانه نوری')
        self.assertNotContains(leaders, 'مدیرخصوصی')
        self.assertNotContains(leaders, '/quantum-yalda/leader-avatar/')
        self.assertEqual(public.get(_leader_avatar_url(admin)).status_code, 404)

    def test_only_active_superusers_can_override_the_photographer(self):
        self.assertNotContains(Client().get(reverse('content:yalda')), 'name="author"')
        for role in (User.Roles.STUDENT, User.Roles.PROFESSOR, User.Roles.CREATOR_ADMIN,
                     User.Roles.PHOTO_MODERATOR, User.Roles.STUDENT_ADMIN, User.Roles.SUPERADMIN):
            with self.subTest(role=role):
                staff = role not in (User.Roles.STUDENT, User.Roles.PROFESSOR)
                actor = User.objects.create_user(f'credit_{role}', role=role, is_staff=staff,
                                                 participant_role=User.Roles.STUDENT if staff else '',
                                                 first_name='نام', last_name='واقعی')
                self.client.force_login(actor)
                landing = self.client.get(reverse('content:yalda'))
                self.assertNotContains(landing, 'name="author"')
                self.assertContains(landing, 'readonly value="نام واقعی"')
                self.client.post(url('upload', 'golden'), {
                    'title': 'پرتو', 'image': self.photo(), 'author': 'نام دیگر', 'author_name': 'نام دیگر',
                    'is_superuser': '1', 'can_set_author': '1',
                })
                entry = self.section.entries.get(user=actor)
                self.assertEqual((entry.author_name, entry.display_name), ('', 'نام واقعی'))
                self.assertEqual(entry.moderation_status, YaldaEntry.Moderation.PENDING)

    def test_superuser_can_upload_multiple_photos_while_others_limited_to_one(self):
        from accounts.models import PhotoReviewNotification

        # Normal student is strictly limited to 1 photo per section
        self.assertEqual(self.upload(self.photo(), 'golden').status_code, 302)
        second_stu = self.upload(self.photo(), 'golden')
        self.assertEqual(second_stu.status_code, 302)
        self.assertEqual(YaldaEntry.objects.filter(user=self.user, section=self.section).count(), 1)
        # Student can still upload 1 in the other section
        self.assertEqual(self.upload(self.photo(), 'yalda').status_code, 302)
        self.assertEqual(YaldaEntry.objects.filter(user=self.user).count(), 2)

        # Superuser can upload unlimited photos to the same section and keep uploading
        superuser = User.objects.create_superuser('multi_super', password=None)
        self.client.force_login(superuser)
        before_notices = PhotoReviewNotification.objects.count()
        for idx in range(3):
            res = self.client.post(
                url('upload', 'golden'),
                {'title': f'Super Photo {idx + 1}', 'image': self.photo()},
            )
            self.assertEqual(res.status_code, 302)
        super_entries = list(
            YaldaEntry.objects.filter(user=superuser, section=self.section).order_by('title')
        )
        self.assertEqual(len(super_entries), 3)
        self.assertTrue(
            all(e.moderation_status == YaldaEntry.Moderation.APPROVED for e in super_entries)
        )
        self.assertEqual(PhotoReviewNotification.objects.count(), before_notices)

        # Upload form remains visible and all 3 entries appear on the Yalda page for superuser
        page = self.client.get(reverse('content:yalda'))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, f'action="{url("upload", "golden")}"')
        self.assertContains(page, 'حالت مدیر کل: ارسال نامحدود تصویر')
        for entry in super_entries:
            self.assertContains(page, entry.title)
            self.assertContains(page, url('delete', 'golden', entry.pk))

        # Superuser still cannot vote on Yalda works
        self.assertEqual(self.client.post(url('vote', 'golden', super_entries[0].pk)).status_code, 403)

        # Superuser can delete one photo while keeping the others
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(
                self.client.post(url('delete', 'golden', super_entries[0].pk)).status_code, 302
            )
        self.assertEqual(YaldaEntry.objects.filter(user=superuser, section=self.section).count(), 2)

    def works(self, n):
        return [self.section.entries.create(user=User.objects.create_user(f'author{i}', first_name=f'Name{i}'),
                                            title=f'Photo{i}') for i in range(n)]

    def test_votes_are_distinct_and_deletion_never_refunds(self):
        first, second, third = self.works(3)
        for work in (first, first, second, third):
            self.client.post(url('vote', 'golden', work.pk))
        self.assertEqual(set(self.section.votes.values_list('entry_id', flat=True)), {first.pk, second.pk})
        first.delete()
        self.client.post(url('vote', 'golden', third.pk))
        self.assertFalse(third.votes.exists())
        self.assertEqual(self.section.votes.filter(entry=None).count(), 1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            YaldaVote.objects.create(section=self.section, entry=third, user=self.user, slot=3)
        other = YaldaSection.objects.get(key='yalda')
        work = other.entries.create(user=second.user, title='New')
        self.client.post(url('vote', 'yalda', work.pk))
        self.assertEqual(work.votes.count(), 1)

    def test_gallery_paging_share_and_rankings(self):
        oldest, *others = self.works(20)
        guest = Client()
        link = url('work', 'golden', oldest.pk)
        context = guest.get(link, {'q': 'missing', 'page': 1}).context
        self.assertEqual(context['selected'], oldest.pk)
        self.assertIn(oldest, context['entries'])
        self.assertGreater(context['entries'].number, 1)
        gallery = url('gallery', 'golden')
        self.assertEqual(list(guest.get(gallery, {'q': 'Photo0'}).context['entries']), [oldest])
        for role in (User.Roles.PROFESSOR, User.Roles.REVIEWER):
            self.client.force_login(User.objects.create_user(role, role=role))
            self.client.post(url('vote', 'golden', oldest.pk))
        context = self.client.get(gallery).context
        self.assertTrue(context['entries'][0].voted)
        self.assertEqual(context['entries'][0].score, 2)
        self.assertEqual(context['section'].remaining, 1)
        self.assertEqual(context['section'].total_votes, 2)
        self.assertEqual(context['section'].leaders[0].name, 'Name0')
        self.section.winners.create(rank=2, name='Editorial')
        context = guest.get(gallery, {'sort': 'newest'}).context
        self.assertEqual(context['entries'][0], others[-1])
        self.assertEqual([x.name for x in context['section'].leaders], ['', 'Editorial', ''])

        newest = others[-1]
        moved_at = oldest.created_at - timedelta(days=1)

        def move_before_fetch(paginator, number):
            YaldaEntry.objects.filter(pk=newest.pk).update(created_at=moved_at)
            return paginator.page(number)

        with patch.object(Paginator, 'get_page', move_before_fetch):
            entries = guest.get(url('work', 'golden', newest.pk), {'sort': 'newest'}).context['entries']
        self.assertIsInstance(entries, Page)
        self.assertEqual(entries.number, 1)
        self.assertEqual(len(entries), entries.paginator.per_page)
        self.assertEqual([work.created_at for work in entries if work.pk == newest.pk], [moved_at])

        def withdraw_before_fetch(paginator, number):
            ProgramBlock.objects.filter(pk=self.event.pk).update(is_published=False)
            return paginator.page(number)

        with patch.object(Paginator, 'get_page', withdraw_before_fetch):
            self.assertEqual(guest.get(link).status_code, 404)

    def test_chess_email_and_published_tabs(self):
        self.client.post(url('chess'), {'name': 'A', 'university': 'B', 'contact': 'a@example.org', 'level': 'beginner'})
        self.assertEqual(YaldaSignup.objects.get().contact, 'a@example.org')
        YaldaSection.objects.filter(key='yalda').update(is_published=False)
        response = self.client.get(url('gallery', 'golden'))
        self.assertNotIn('yalda', [s.key for s in response.context['sections']])

    def test_closed_controls(self):
        self.upload(self.photo())
        entry = self.section.entries.get()
        self.section.submissions_open = self.section.voting_open = False
        self.section.save()
        self.client.post(url('vote', 'golden', entry.pk))
        self.client.post(url('delete', 'golden', entry.pk))
        self.assertTrue(self.section.entries.exists())
        self.assertFalse(self.section.votes.exists())


@skipUnlessDBFeature('has_select_for_update')
class ConcurrentYaldaVotes(TransactionTestCase):
    def test_three_simultaneous_requests_consume_two_slots(self):
        ProgramBlock.objects.update_or_create(slot='yalda', defaults={'is_published': True})
        section, _ = YaldaSection.objects.update_or_create(key='golden', defaults={
            'title': 'golden', 'is_published': True, 'voting_open': True,
        })
        voter = User.objects.create_user('voter')
        requests = []
        for i in range(3):
            work = section.entries.create(user=User.objects.create_user(f'photographer{i}'), title='Photo')
            client = Client()
            client.force_login(voter)
            requests.append((client, url('vote', section.key, work.pk)))
        barrier = Barrier(len(requests), timeout=10)

        def cast(pair):
            client, target = pair
            try:
                barrier.wait()
                return client.post(target).status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=len(requests)) as pool:
            self.assertEqual(list(pool.map(cast, requests)), [302, 302, 302])
        self.assertCountEqual(section.votes.filter(user=voter).values_list('slot', flat=True), [1, 2])
