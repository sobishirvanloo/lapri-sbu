"""Atomic avatar moderation; only the approved slot can be served publicly."""
from functools import partial

from django.db import transaction

from accounts.models import User


def approve_avatar(user_id):
    with transaction.atomic():
        user = User.objects.select_for_update().get(pk=user_id)
        if not user.pending_avatar:
            return False
        previous = user.avatar.name
        user.avatar = user.pending_avatar.name
        user.pending_avatar = ''
        user.save(update_fields=['avatar', 'pending_avatar'])
        if previous and previous != user.avatar.name:
            transaction.on_commit(partial(user.avatar.storage.delete, previous), robust=True)
    return True


def reject_avatar(user_id):
    with transaction.atomic():
        user = User.objects.select_for_update().get(pk=user_id)
        if not user.pending_avatar:
            return False
        pending = user.pending_avatar.name
        storage = user.pending_avatar.storage
        user.pending_avatar = ''
        user.save(update_fields=['pending_avatar'])
        transaction.on_commit(partial(storage.delete, pending), robust=True)
    return True
