"""Every new photo creates private, durable content-manager alerts."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from accounts.models import PhotoReviewNotification, User
from content.models import ProgramBlock, YaldaSection
from tests.helpers import seed


def photo():
    image = BytesIO()
    Image.new('RGB', (120, 120), 'blue').save(image, 'PNG')
    return SimpleUploadedFile('new.png', image.getvalue(), content_type='image/png')


def avatar_payload():
    return {'avatar_file': photo(), 'first_name': 'علی', 'last_name': 'رضایی',
            'email': 'person@example.org', 'institution': 'دانشگاه'}


class PhotoReviewNotificationTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(override_settings(MEDIA_ROOT=Path(tmp.name)))
        seed()
        ProgramBlock.objects.filter(slot='yalda').update(is_published=True)
        YaldaSection.objects.filter(key='golden').update(is_published=True, submissions_open=True)
        self.creator = User.objects.create_user('content_mod', role=User.Roles.CREATOR_ADMIN, is_staff=True)
        self.creator.groups.add(Group.objects.get(name='creator_admins'))
        self.creator2 = User.objects.create_user('content_mod2', role=User.Roles.CREATOR_ADMIN, is_staff=True)
        self.creator2.groups.add(Group.objects.get(name='creator_admins'))
        self.superadmin = User.objects.create_superuser('content_super', password=None)
        self.uploader = User.objects.create_user('photographer', first_name='علی', last_name='رضایی',
                                                 email='person@example.org', phone='09123456789',
                                                 institution='دانشگاه')
        self.client.force_login(self.uploader)

    def test_each_upload_notifies_each_content_admin_once_and_exposes_contact_privately(self):
        self.assertEqual(self.client.post('/profile/', avatar_payload()).status_code, 302)
        self.assertEqual(self.client.post('/profile/', avatar_payload()).status_code, 302)
        self.assertEqual(self.client.post(reverse('content:yalda_upload', args=['golden']),
                                          {'title': 'اثر من', 'image': photo()}).status_code, 302)
        for recipient in (self.creator, self.creator2, self.superadmin):
            notices = PhotoReviewNotification.objects.filter(recipient=recipient)
            self.assertEqual(notices.count(), 3)
            self.assertEqual(notices.filter(kind='avatar').count(), 2)
            self.assertEqual(notices.filter(kind='competition').count(), 1)
            self.assertTrue(all(n.uploader_id == self.uploader.pk for n in notices))
        self.client.force_login(self.creator)
        dashboard = self.client.get(reverse('creator_admin:photo_review'))
        self.assertContains(dashboard, 'person@example.org')
        self.assertContains(dashboard, '09123456789')
        self.assertContains(dashboard, 'دانشگاه')
        avatar_queue = self.client.get(reverse('creator_admin:accounts_avatarreview_changelist'))
        contest_queue = self.client.get(reverse('creator_admin:content_yaldaentry_changelist'))
        self.assertContains(avatar_queue, 'person@example.org')
        self.assertContains(contest_queue, '09123456789')
        data = self.client.get(reverse('creator_admin:photo_notification_feed')).json()
        self.assertEqual(data['unread_count'], 3)
        self.assertEqual(len(data['recent']), 3)

    def test_mark_read_only_own_notifications_and_reject_unauthorized_requests(self):
        self.client.post('/profile/', avatar_payload())
        notice = PhotoReviewNotification.objects.get(recipient=self.creator)
        endpoint = reverse('creator_admin:photo_notification_read', args=[notice.pk])
        feed = reverse('creator_admin:photo_notification_feed')
        self.client.force_login(self.uploader)
        self.assertNotEqual(self.client.get(reverse('creator_admin:photo_review')).status_code, 200)
        self.assertNotEqual(self.client.get(feed).status_code, 200)
        self.client.post(endpoint)
        notice.refresh_from_db()
        self.assertIsNone(notice.read_at)
        self.client.force_login(self.creator2)
        self.assertEqual(self.client.post(endpoint).status_code, 404)
        self.client.force_login(self.creator)
        self.assertEqual(self.client.get(endpoint).status_code, 405)
        self.assertEqual(self.client.post(endpoint).status_code, 302)
        notice.refresh_from_db()
        self.assertIsNotNone(notice.read_at)
        self.assertEqual(self.client.get(feed).json()['unread_count'], 0)
        self.client.force_login(self.creator2)
        self.assertEqual(self.client.get(feed).json()['unread_count'], 1)

    def test_dashboard_shows_each_reviewers_new_photo_count_and_private_refresh(self):
        self.client.post('/profile/', avatar_payload())
        self.client.post('/profile/', avatar_payload())
        self.client.force_login(self.creator)
        dashboard_url = reverse('creator_admin:photo_review')
        response = self.client.get(dashboard_url)
        self.assertContains(response, 'id="new-photo-count">۲</span>')
        self.assertContains(response, 'data-refresh-url="%s"' % dashboard_url)
        self.assertContains(response, 'js/photo_review_dashboard.js')
        self.assertIn('no-store', response['Cache-Control'])
        notice = PhotoReviewNotification.objects.filter(recipient=self.creator).first()
        self.client.post(reverse('creator_admin:photo_notification_read', args=[notice.pk]))
        self.assertContains(self.client.get(dashboard_url), 'id="new-photo-count">۱</span>')
        self.client.force_login(self.creator2)
        self.assertContains(self.client.get(dashboard_url), 'id="new-photo-count">۲</span>')
        self.client.force_login(self.uploader)
        self.assertNotEqual(self.client.get(dashboard_url).status_code, 200)

    def test_invalid_image_does_not_generate_notification(self):
        bad = SimpleUploadedFile('bad.png', b'<svg>bad</svg>', content_type='image/png')
        self.assertEqual(self.client.post('/profile/', {'avatar_file': bad}).status_code, 400)
        self.assertFalse(PhotoReviewNotification.objects.exists())
