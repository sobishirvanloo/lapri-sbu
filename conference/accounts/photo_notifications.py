"""Durable, per-reviewer photo-upload alerts (created in the upload transaction)."""
from django.db.models import Q
from django.urls import reverse

from accounts.models import PhotoReviewNotification, User


def notify_photo_upload(*, uploader, kind, object_key):
    """Store one alert per active content admin and superadmin per submission."""
    if kind not in PhotoReviewNotification.Kind.values:
        raise ValueError('Unsupported photo notification kind')
    recipients = (
        User.objects.filter(is_active=True, is_staff=True)
        .filter(
            Q(is_superuser=True)
            | Q(role=User.Roles.CREATOR_ADMIN, groups__name='creator_admins')
            | Q(role=User.Roles.PHOTO_MODERATOR, groups__name='photo_moderators')
        )
        .values_list('pk', flat=True)
        .distinct()
    )
    PhotoReviewNotification.objects.bulk_create([
        PhotoReviewNotification(recipient_id=pk, uploader_id=uploader.pk,
                                kind=kind, object_key=str(object_key))
        for pk in recipients
    ])


def notice_queue_url(kind):
    if kind == PhotoReviewNotification.Kind.AVATAR:
        return reverse('creator_admin:accounts_avatarreview_changelist')
    return reverse('creator_admin:content_yaldaentry_changelist') + '?moderation_status__exact=pending'
