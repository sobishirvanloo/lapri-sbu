"""Support domain helpers: rate limiting, least-busy chat routing, sanitization, and bans."""
from datetime import timedelta

from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from accounts.models import User
from audit.models import AuditLog
from audit.utils import get_client_ip, log_event
from support.models import ChatMessage, ChatRoom, SupportAgentStatus, Ticket

CHAT_RATE_LIMIT_PER_MIN = 10
TICKET_RATE_LIMIT_PER_HOUR = 2
AGENT_ONLINE_TTL_SECONDS = 120
MAX_CHAT_LENGTH = 2000
MAX_TICKET_SUBJECT = 200
MAX_TICKET_LENGTH = 4000
AUDIT_BODY_EXCERPT = 500


def clean_plain_text(text, *, max_length=MAX_CHAT_LENGTH):
    """Normalize plain text: keep newlines/tabs, drop NUL and other control chars."""
    raw = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    raw = "".join(ch for ch in raw if ch in "\n\t" or ord(ch) >= 32)
    return raw.strip()[:max_length]


def is_support_banned(user):
    return (
        not user.is_authenticated
        or not user.is_active
        or bool(getattr(user, "is_support_banned", False))
    )


def can_operate_chat(user):
    """True for active support agents and superadmins who are not banned."""
    if not user.is_authenticated or not user.is_active:
        return False
    if getattr(user, "is_support_banned", False):
        return False
    return bool(user.is_superuser or user.role == User.Roles.SUPPORT_AGENT)


def request_client_ip(request):
    return get_client_ip(request)


def scope_client_ip(scope):
    """Client IP for WebSocket scopes.

    The app port is not published; only Caddy (a trusted proxy) can reach it,
    so its X-Forwarded-For header is the real client address.
    """
    headers = dict(scope.get("headers") or [])
    forwarded = headers.get(b"x-forwarded-for", b"").decode("latin1")
    if forwarded:
        candidate = forwarded.split(",")[0].strip()
        if candidate:
            return candidate
    client = scope.get("client")
    return client[0] if client else None


# ---------------------------------------------------------------------------
# Rate limiting (per user and per IP)
# ---------------------------------------------------------------------------
def chat_rate_limited(user, ip=None):
    cutoff = timezone.now() - timedelta(seconds=60)
    if ChatMessage.objects.filter(sender=user, created_at__gte=cutoff).count() >= CHAT_RATE_LIMIT_PER_MIN:
        return True
    if ip and ChatMessage.objects.filter(sender_ip=ip, created_at__gte=cutoff).count() >= CHAT_RATE_LIMIT_PER_MIN:
        return True
    return False


def ticket_rate_limited(user, ip=None):
    cutoff = timezone.now() - timedelta(hours=1)
    if Ticket.objects.filter(user=user, created_at__gte=cutoff).count() >= TICKET_RATE_LIMIT_PER_HOUR:
        return True
    if ip and Ticket.objects.filter(ip_address=ip, created_at__gte=cutoff).count() >= TICKET_RATE_LIMIT_PER_HOUR:
        return True
    return False


# ---------------------------------------------------------------------------
# Agent presence and routing
# ---------------------------------------------------------------------------
def touch_agent_online(user, *, online=True):
    if not can_operate_chat(user):
        return None
    status_obj, _ = SupportAgentStatus.objects.get_or_create(user=user)
    status_obj.is_online = online
    status_obj.save(update_fields=["is_online", "last_seen_at"])
    return status_obj


def pick_least_busy_online_agent():
    """Online agent (or superadmin) with the fewest open chat rooms."""
    cutoff = timezone.now() - timedelta(seconds=AGENT_ONLINE_TTL_SECONDS)
    agents = (
        User.objects.filter(
            Q(role=User.Roles.SUPPORT_AGENT) | Q(is_superuser=True),
            is_active=True,
            is_support_banned=False,
            support_status__is_online=True,
            support_status__last_seen_at__gte=cutoff,
        )
        .annotate(
            active_chats=Count(
                "assigned_chats",
                filter=Q(assigned_chats__status=ChatRoom.Status.OPEN),
            )
        )
        .order_by("active_chats", "support_status__last_seen_at", "pk")
    )
    return agents.first()


# ---------------------------------------------------------------------------
# Chat rooms and messages
# ---------------------------------------------------------------------------
def agent_payload(agent):
    if agent is None:
        return None
    return {"id": agent.pk, "name": agent.display_name}


def serialize_message(message):
    return {
        "id": message.pk,
        "body": message.body,
        "is_agent": message.is_agent,
        "sender_name": message.sender_name,
        "created_at": message.created_at.isoformat(),
    }


def open_room_for(user):
    return (
        ChatRoom.objects.select_related("agent")
        .filter(user=user, status=ChatRoom.Status.OPEN)
        .order_by("-pk")
        .first()
    )


def open_room_snapshot(user):
    room = open_room_for(user)
    if room is None:
        return None
    return {"room_id": room.pk, "agent": agent_payload(room.agent)}


def _assign_best_agent(room):
    """Assign the least-busy online agent if the room is still unassigned."""
    agent = pick_least_busy_online_agent()
    if agent is None:
        return False
    room.agent = agent
    return True


@transaction.atomic
def get_or_create_open_room(user):
    # Serialize room creation per user (no partial unique index on MySQL).
    User.objects.select_for_update().filter(pk=user.pk).first()
    room = (
        ChatRoom.objects.select_for_update()
        .select_related("agent")
        .filter(user=user, status=ChatRoom.Status.OPEN)
        .order_by("-pk")
        .first()
    )
    if room is None:
        room = ChatRoom.objects.create(user=user)
    if room.agent_id is None and _assign_best_agent(room):
        room.save(update_fields=["agent"])
    return room


def _log_chat(room, message, actor):
    log_event(
        event=AuditLog.Event.SUPPORT_CHAT,
        area=AuditLog.Area.SUPPORT,
        user=actor,
        object_repr=f"chat room #{room.pk}",
        details={
            "room_id": room.pk,
            "message_id": message.pk,
            "body": message.body[:AUDIT_BODY_EXCERPT],
            "sender_name": message.sender_name,
            "sender_username": message.sender_username,
            "is_agent": message.is_agent,
            "agent_id": room.agent_id,
            "agent_name": room.agent.display_name if room.agent_id else "",
        },
    )


def _save_chat_message(room, *, sender, is_agent, body, ip):
    message = ChatMessage.objects.create(
        room=room,
        sender=sender,
        sender_name=sender.display_name,
        sender_username=sender.username,
        is_agent=is_agent,
        body=body,
        sender_ip=ip,
    )
    room.updated_at = message.created_at
    return message


@transaction.atomic
def post_user_chat_message(user, body, ip=None):
    """Store a participant message (rate limited, XSS-safe plain text)."""
    text = clean_plain_text(body, max_length=MAX_CHAT_LENGTH)
    if not text:
        return {"ok": False, "code": "empty", "text": "متن پیام خالی است."}
    if is_support_banned(user):
        return {"ok": False, "code": "banned", "text": "امکان ارسال پیام برای شما مسدود شده است.", "close": True}
    room = get_or_create_open_room(user)
    if chat_rate_limited(user, ip):
        return {"ok": False, "code": "rate_limit", "text": "تعداد پیام‌ها زیاد است؛ کمی بعد دوباره تلاش کنید."}
    room = ChatRoom.objects.select_for_update().select_related("agent").get(pk=room.pk)
    if room.status != ChatRoom.Status.OPEN:
        return {"ok": False, "code": "closed", "text": "این گفت‌وگو بسته شده است.", "close": True}
    agent_changed = False
    if room.agent_id is None and _assign_best_agent(room):
        agent_changed = True
    message = _save_chat_message(room, sender=user, is_agent=False, body=text, ip=ip)
    room.save(update_fields=["agent", "updated_at"])
    _log_chat(room, message, actor=user)
    return {
        "ok": True,
        "room_id": room.pk,
        "message": serialize_message(message),
        "agent": agent_payload(room.agent),
        "agent_changed": agent_changed,
    }


@transaction.atomic
def post_agent_message(agent, room, body, ip=None):
    """Store a support reply; claims an unassigned room for this agent."""
    text = clean_plain_text(body, max_length=MAX_CHAT_LENGTH)
    if not text:
        return {"ok": False, "code": "empty", "text": "متن پیام خالی است."}
    room = ChatRoom.objects.select_for_update().select_related("user", "agent").get(pk=room.pk)
    if room.status != ChatRoom.Status.OPEN:
        return {"ok": False, "code": "closed", "text": "این گفت‌وگو بسته شده است."}
    if is_support_banned(room.user):
        return {"ok": False, "code": "banned", "text": "کاربر مسدود شده است."}
    if room.agent_id is not None and room.agent_id != agent.pk and not agent.is_superuser:
        return {"ok": False, "code": "forbidden", "text": "این گفت‌وگو به اپراتور دیگری تخصیص یافته است."}
    if chat_rate_limited(agent):
        return {"ok": False, "code": "rate_limit", "text": "تعداد پیام‌ها زیاد است؛ کمی بعد دوباره تلاش کنید."}
    claimed = room.agent_id is None
    if claimed:
        room.agent = agent
    newest_user_msg_id = (
        room.messages.filter(is_agent=False).order_by("-pk").values_list("pk", flat=True).first()
        or 0
    )
    update_fields = ["agent", "updated_at"]
    if newest_user_msg_id > room.agent_last_read_message_id:
        room.agent_last_read_message_id = newest_user_msg_id
        update_fields.append("agent_last_read_message_id")
    message = _save_chat_message(room, sender=agent, is_agent=True, body=text, ip=ip)
    room.save(update_fields=update_fields)
    _log_chat(room, message, actor=agent)
    return {
        "ok": True,
        "room_id": room.pk,
        "message": serialize_message(message),
        "agent": agent_payload(room.agent),
        "claimed": claimed,
    }


@transaction.atomic
def claim_room(agent, room_id):
    room = (
        ChatRoom.objects.select_for_update()
        .select_related("user", "agent")
        .filter(pk=room_id, status=ChatRoom.Status.OPEN)
        .first()
    )
    if room is None:
        return None
    if room.agent_id is not None and room.agent_id != agent.pk:
        return None
    room.agent = agent
    room.save(update_fields=["agent"])
    return room


@transaction.atomic
def close_room(actor, room_id):
    room = ChatRoom.objects.select_for_update().filter(pk=room_id).first()
    if room is None:
        return None
    if not actor.is_superuser and room.agent_id != actor.pk:
        return None
    if room.status != ChatRoom.Status.CLOSED:
        room.status = ChatRoom.Status.CLOSED
        room.save(update_fields=["status"])
    return room


@transaction.atomic
def ban_user_from_support(target_user, *, actor, request=None):
    """Block a user from support chat and tickets, and close their open chats."""
    target_user.is_support_banned = True
    target_user.save(update_fields=["is_support_banned"])
    ChatRoom.objects.filter(user=target_user, status=ChatRoom.Status.OPEN).update(
        status=ChatRoom.Status.CLOSED
    )
    log_event(
        event=AuditLog.Event.SUPPORT_BAN,
        area=AuditLog.Area.SUPPORT,
        user=actor,
        request=request,
        object_repr=f"support ban: {target_user.username}",
        details={
            "target_user_id": target_user.pk,
            "target_username": target_user.username,
            "target_full_name": target_user.display_name,
        },
    )


# ---------------------------------------------------------------------------
# Tickets
# ---------------------------------------------------------------------------
@transaction.atomic
def create_ticket(user, *, category, subject, message, ip=None):
    subject_text = clean_plain_text(subject, max_length=MAX_TICKET_SUBJECT)
    body = clean_plain_text(message, max_length=MAX_TICKET_LENGTH)
    if not subject_text or not body:
        return {"ok": False, "text": "موضوع و شرح درخواست را کامل وارد کنید."}
    if is_support_banned(user):
        return {"ok": False, "text": "امکان ثبت تیکت برای شما مسدود شده است."}
    if ticket_rate_limited(user, ip):
        return {"ok": False, "text": "در هر ساعت حداکثر دو تیکت می‌توانید ثبت کنید؛ کمی بعد دوباره تلاش کنید."}
    ticket = Ticket.objects.create(
        user=user,
        category=category,
        subject=subject_text,
        message=body,
        ip_address=ip,
    )
    log_event(
        event=AuditLog.Event.SUPPORT_TICKET,
        area=AuditLog.Area.SUPPORT,
        user=user,
        object_repr=f"ticket #{ticket.pk}",
        details={
            "ticket_id": ticket.pk,
            "category": ticket.category,
            "sender_name": user.display_name,
            "sender_username": user.username,
        },
    )
    from support.realtime import notify_agents
    transaction.on_commit(lambda: notify_agents("ticket_new", room_id=0))
    return {"ok": True, "ticket": ticket}
