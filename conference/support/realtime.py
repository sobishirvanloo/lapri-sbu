"""Channel group names and broadcast helpers for the live chat."""
import logging

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

logger = logging.getLogger(__name__)

AGENT_INBOX_GROUP = "support_agents_inbox"


def room_group(room_id):
    return f"support_room_{room_id}"


def user_group(user_id):
    return f"support_user_{user_id}"


def agent_group(agent_id):
    return f"support_agent_{agent_id}"


def _send(group, payload):
    layer = get_channel_layer()
    if layer is None:
        return False
    try:
        async_to_sync(layer.group_send)(group, payload)
        return True
    except Exception:  # Redis hiccup must never break an HTTP reply.
        logger.exception("support realtime broadcast failed")
        return False


def notify_room(room_id, payload, *, user_id=None):
    sent_room = _send(room_group(room_id), payload)
    sent_user = _send(user_group(user_id), payload) if user_id else False
    return bool(sent_room or sent_user)


def notify_agents(kind, *, room_id, agent_id=None):
    event = {"kind": kind, "room_id": room_id, "agent_id": agent_id}
    payload = {"type": "inbox.event", "event": event}
    _send(AGENT_INBOX_GROUP, payload)
    if agent_id:
        _send(agent_group(agent_id), payload)
