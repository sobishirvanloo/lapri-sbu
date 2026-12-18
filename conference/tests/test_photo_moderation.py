"""Photo submissions are private until a content admin explicitly approves them."""
from pathlib import Path
from tempfile import TemporaryDirectory
from io import BytesIO

from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from accounts.models import User
from content.models import ProgramBlock, YaldaSection
from content.yalda_models import YaldaEntry
from tests.helpers import seed


def photo():
    output = BytesIO()
    Image.new('RGB', (120, 120), 'red').save(output, 'PNG')
    return SimpleUploadedFile('safe.png', output.getvalue(), content_type='image/png')


class PhotoModerationTests(TestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.media_root = Path(root.name)
        self.enterContext(override_settings(MEDIA_ROOT=self.media_root))
        seed()
        ProgramBlock.objects.update_or_create(slot='yalda', defaults={'is_published': True})
        self.section = YaldaSection.objects.update_or_create(key='golden', defaults={
            'title': 'فوتون طلایی', 'is_published': True,
            'submissions_open': True, 'voting_open': True,
        })[0]
        self.owner = User.objects.create_user('photo_owner')
        self.other = User.objects.create_user('photo_other')
        self.client.force_login(self.owner)

    def test_avatar_pending_private_and_admin_can_publish_or_reject(self):
        self.client.post('/profile/', {'avatar_file': photo()})
        self.owner.refresh_from_db()
        self.assertFalse(self.owner.avatar)
        self.assertTrue(self.owner.pending_avatar)
        self.assertContains(self.client.get('/profile/'), 'در انتظار تأیید ادمین')
        self.assertEqual(self.client.get('/profile/avatar/').status_code, 404)
        self.assertEqual(self.client.get('/media/' + self.owner.pending_avatar.name).status_code, 404)
        self.assertEqual(self.client.get('/profile/avatar/pending/').status_code, 200)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get('/profile/avatar/pending/').status_code, 404)
        from accounts.photo_moderation import approve_avatar, reject_avatar
        with self.captureOnCommitCallbacks(execute=True):
            self.assertTrue(approve_avatar(self.owner.pk))
        self.owner.refresh_from_db()
        self.assertTrue(self.owner.avatar)
        self.assertFalse(self.owner.pending_avatar)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get('/profile/avatar/').status_code, 200)
        prior = self.owner.avatar.name
        self.client.post('/profile/', {'avatar_file': photo()})
        self.owner.refresh_from_db()
        self.assertEqual(self.owner.avatar.name, prior)
        pending = self.owner.pending_avatar.name
        with self.captureOnCommitCallbacks(execute=True):
            self.assertTrue(reject_avatar(self.owner.pk))
        self.owner.refresh_from_db()
        self.assertEqual(self.owner.avatar.name, prior)
        self.assertFalse(self.owner.pending_avatar)
        self.assertFalse((self.media_root / pending).exists())

    def test_photo_work_private_until_approval_and_no_vote_on_pending(self):
        response = self.client.post(reverse('content:yalda_upload', args=['golden']),
                                    {'title': 'پرتو', 'image': photo()})
        self.assertEqual(response.status_code, 302)
        entry = YaldaEntry.objects.get(user=self.owner, section=self.section)
        self.assertEqual(entry.moderation_status, YaldaEntry.Moderation.PENDING)
        self.assertContains(self.client.get(reverse('content:yalda')), 'در انتظار تأیید ادمین')
        image_url = reverse('content:yalda_image', args=[entry.pk])
        gallery_url = reverse('content:yalda_gallery', args=['golden'])
        work_url = reverse('content:yalda_work', args=['golden', entry.pk])
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(image_url).status_code, 404)
        self.assertEqual(self.client.get('/media/' + entry.image.name).status_code, 404)
        self.assertEqual(self.client.get(work_url).status_code, 404)
        self.assertEqual(self.client.post(reverse('content:yalda_vote', args=['golden', entry.pk])).status_code, 404)
        self.assertNotContains(self.client.get(gallery_url), 'پرتو')
        entry.moderation_status = YaldaEntry.Moderation.APPROVED
        entry.save(update_fields=['moderation_status'])
        self.assertEqual(self.client.get(image_url).status_code, 200)
        self.assertContains(self.client.get(gallery_url), 'پرتو')
        entry.moderation_status = YaldaEntry.Moderation.REJECTED
        entry.save(update_fields=['moderation_status'])
        self.assertEqual(self.client.get(image_url).status_code, 404)
        self.assertNotContains(self.client.get(gallery_url), 'پرتو')

    def test_creator_admin_can_approve_avatar_and_competition_from_queues(self):
        self.client.post('/profile/', {'avatar_file': photo()})
        self.client.post(reverse('content:yalda_upload', args=['golden']), {'title': 'منتظر', 'image': photo()})
        entry = YaldaEntry.objects.get(user=self.owner)
        creator = User.objects.create_user('photo_creator', role=User.Roles.CREATOR_ADMIN, is_staff=True)
        creator.groups.add(Group.objects.get(name='creator_admins'))
        self.client.force_login(creator)
        avatar_queue = reverse('creator_admin:accounts_avatarreview_changelist')
        contest_queue = reverse('creator_admin:content_yaldaentry_changelist')
        review_home = reverse('creator_admin:photo_review')
        self.assertContains(self.client.get(review_home), 'بررسی تصاویر')
        self.assertContains(self.client.get(review_home), avatar_queue)
        self.assertContains(self.client.get(review_home), contest_queue)
        self.assertContains(self.client.get(avatar_queue), 'photo_owner')
        self.assertContains(self.client.get(contest_queue + '?moderation_status__exact=pending'), 'منتظر')
        preview_url = reverse('creator_admin:accounts_avatarreview_preview', args=[self.owner.pk])
        self.assertEqual(self.client.get(preview_url).status_code, 200)
        self.assertEqual(self.client.get(reverse('creator_admin:accounts_user_changelist')).status_code, 403)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.client.post(avatar_queue, {
                'action': 'approve_selected', '_selected_action': [str(self.owner.pk)], 'index': '0',
            }).status_code, 302)
        self.owner.refresh_from_db()
        self.assertTrue(self.owner.avatar)
        self.assertFalse(self.owner.pending_avatar)
        self.assertEqual(self.client.get(preview_url).status_code, 404)
        self.assertEqual(self.client.post(contest_queue, {
            'action': 'approve_photos', '_selected_action': [str(entry.pk)], 'index': '0',
        }).status_code, 302)
        entry.refresh_from_db()
        self.assertEqual(entry.moderation_status, YaldaEntry.Moderation.APPROVED)

    def test_review_queue_access_restricted_to_content_admin(self):
        self.client.post('/profile/', {'avatar_file': photo()})
        queue = reverse('creator_admin:accounts_avatarreview_changelist')
        dashboard = reverse('creator_admin:photo_review')
        self.assertNotEqual(self.client.get(queue).status_code, 200)
        self.assertNotEqual(self.client.get(dashboard).status_code, 200)
        admin = User.objects.create_superuser('review_super', password=None)
        self.client.force_login(admin)
        self.assertContains(self.client.get(queue), 'photo_owner')
