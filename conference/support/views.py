"""Support ticketing page, live-chat widget API and the support-agent panel."""
import functools
import json

from django.contrib import messages
from django.contrib.auth.views import LoginView, LogoutView, redirect_to_login
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Exists, F, OuterRef, Q, Subquery
from django.db import transaction
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from accounts.models import User
from accounts.views import BasePasswordChangeView
from content.views import public_context
from support import services
from support.forms import SupportLoginForm, TicketForm
from support.models import ChatMessage, ChatRoom, Ticket, TicketRead, TicketReply
from support.realtime import notify_agents, notify_room

CONTACT_LOGIN_URL = "/student/login/"


# ---------------------------------------------------------------------------
# Support-agent portal (login / logout / password change / panel)
# ---------------------------------------------------------------------------
class SupportLoginView(LoginView):
    template_name = "auth/login.html"
    authentication_form = SupportLoginForm

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            {
                "area": "support",
                "page_title": "ورود اپراتورهای پشتیبانی",
                "login_action": reverse_lazy("support:login"),
                "public_auth": True,
            }
        )
        return context

    def get_success_url(self):
        target = self.get_redirect_url()
        panel = str(reverse_lazy("support:panel"))
        if target and target.startswith(panel) and target.split("?", 1)[0] != self.request.path:
            return target
        return panel


class SupportLogoutView(LogoutView):
    """POST-only logout (the audit signal records the event)."""

    next_page = reverse_lazy("support:login")


class SupportPasswordChangeView(BasePasswordChangeView):
    area = "support"
    allowed_roles = (User.Roles.SUPPORT_AGENT,)
    allow_superuser = True
    login_url = "/support/login/"
    success_url = reverse_lazy("support:panel")


def agent_required(view):
    @functools.wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path(), reverse_lazy("support:login"))
        if not services.can_operate_chat(request.user):
            raise PermissionDenied("دسترسی به این بخش مجاز نیست.")
        return view(request, *args, **kwargs)

    return wrapper


@agent_required
@require_GET
def panel(request):
    return render(request, "support/panel.html", {"area": "support", "public_auth": False})


# ---------------------------------------------------------------------------
# Public contact page and tickets
# ---------------------------------------------------------------------------
@require_http_methods(["GET", "POST"])
def contact(request):
    user = request.user
    form = None
    if request.method == "POST":
        if not user.is_authenticated:
            return redirect_to_login(request.get_full_path(), CONTACT_LOGIN_URL)
        form = TicketForm(request.POST)
        if form.is_valid():
            result = services.create_ticket(
                user,
                category=form.cleaned_data["category"],
                subject=form.cleaned_data["subject"],
                message=form.cleaned_data["message"],
                ip=services.request_client_ip(request),
            )
            if result["ok"]:
                messages.success(request, f"تیکت شما با شماره #{result['ticket'].pk} ثبت شد.")
                return redirect("support:contact")
            form.add_error(None, result["text"])
    tickets = []
    if user.is_authenticated:
        tickets = list(
            Ticket.objects.filter(user=user).prefetch_related("replies").order_by("-created_at")[:20]
        )
    return render(
        request,
        "support/contact.html",
        {
            **public_context(),
            "form": form or TicketForm(),
            "tickets": tickets,
            "banned": user.is_authenticated and services.is_support_banned(user),
        },
    )


@never_cache
@require_http_methods(["GET", "HEAD"])
def agent_avatar(request, token):
    """Serve sanitized WebP avatar strictly for active support agents/superadmins via signed token."""
    if not request.user.is_authenticated or not request.user.is_active:
        return HttpResponse(status=403)
    agent = services.resolve_agent_from_avatar_token(token)
    if agent is None or not agent.avatar:
        raise Http404
    try:
        stream = agent.avatar.open("rb")
    except (OSError, ValueError) as exc:
        raise Http404 from exc
    response = FileResponse(stream, content_type="image/webp", filename="agent-avatar.webp")
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Security-Policy"] = "default-src 'none'; sandbox"
    response["Cache-Control"] = "private, no-store"
    return response


@never_cache
@require_GET
def chat_history(request):
    if not request.user.is_authenticated:
        resp = JsonResponse({"detail": "login_required"}, status=401)
        resp["Cache-Control"] = "private, no-store"
        return resp
    user = request.user
    if services.is_support_banned(user):
        resp = JsonResponse({"banned": True, "room_id": None, "agent": None, "messages": []})
        resp["Cache-Control"] = "private, no-store"
        return resp
    expired_rooms = services.expire_idle_rooms(user=user)
    if expired_rooms:
        def broadcast_expired():
            for old_room_id, old_user_id, old_agent_id in expired_rooms:
                notify_room(old_room_id, {"type": "chat.closed", "reason": "expired"}, user_id=old_user_id)
                notify_agents("room_closed", room_id=old_room_id, agent_id=old_agent_id)
        transaction.on_commit(broadcast_expired)
    room = services.open_room_for(user)
    if room is None:
        resp = JsonResponse(
            {
                "room_id": None,
                "agent": None,
                "messages": [],
                "expired": bool(expired_rooms),
            }
        )
        resp["Cache-Control"] = "private, no-store"
        return resp
    after_raw = request.GET.get("after", "").strip()
    base_qs = room.messages.select_related("sender")
    if after_raw.isdecimal() and len(after_raw) <= 18:
        messages_qs = list(base_qs.filter(pk__gt=int(after_raw)).order_by("pk")[:200])
    else:
        messages_qs = list(reversed(list(base_qs.order_by("-pk")[:200])))
    resp = JsonResponse(
        {
            "room_id": room.pk,
            "agent": services.agent_payload(room.agent),
            "messages": [services.serialize_message(m) for m in messages_qs],
            "expired": bool(expired_rooms),
        }
    )
    resp["Cache-Control"] = "private, no-store"
    return resp


@never_cache
@require_POST
def chat_send(request):
    """HTTP fallback for sending chat messages when WebSocket upgrade is unavailable."""
    if not request.user.is_authenticated or not request.user.is_active:
        return JsonResponse({"ok": False, "code": "login_required", "text": "ابتدا وارد حساب کاربری شوید."}, status=401)
    if request.content_type == "application/json":
        try:
            payload = json.loads(request.body or b"{}")
        except (ValueError, TypeError):
            return JsonResponse({"ok": False, "code": "invalid_json", "text": "درخواست نامعتبر است."}, status=400)
        body = payload.get("body") if isinstance(payload, dict) else None
    else:
        body = request.POST.get("body")
    if not isinstance(body, str):
        return JsonResponse({"ok": False, "code": "invalid_body", "text": "متن پیام نامعتبر است."}, status=400)

    result = services.post_user_chat_message(
        request.user, body, ip=services.request_client_ip(request)
    )
    if not result["ok"]:
        status = 403 if result["code"] == "banned" else (429 if result["code"] == "rate_limit" else 400)
        return JsonResponse(
            {"ok": False, "code": result["code"], "text": result["text"], "close": bool(result.get("close"))},
            status=status,
        )

    user_id = request.user.pk
    room_id = result["room_id"]
    agent = result.get("agent") or {}

    def broadcast():
        for old_room_id, old_user_id, old_agent_id in result.get("expired_rooms") or ():
            notify_agents("room_closed", room_id=old_room_id, agent_id=old_agent_id)
        notify_room(room_id, {"type": "chat.message", "message": result["message"]}, user_id=user_id)
        if result.get("agent_changed"):
            notify_room(room_id, {"type": "chat.agent", "agent": result["agent"]}, user_id=user_id)
        notify_agents("message", room_id=room_id, agent_id=agent.get("id"))

    transaction.on_commit(broadcast)
    return JsonResponse(
        {
            "ok": True,
            "room_id": room_id,
            "message": result["message"],
            "agent": result["agent"],
        }
    )


# ---------------------------------------------------------------------------
# Agent panel JSON API
# ---------------------------------------------------------------------------
def _user_brief(user):
    # Privacy: agents only ever see display name and username.
    return {"display_name": user.display_name, "username": user.username}


def _room_brief(room):
    last_message_at = getattr(room, "last_message_at", None)
    unread_count = getattr(room, "unread_count", 0) or 0
    return {
        "id": room.pk,
        "user": _user_brief(room.user),
        "status": room.status,
        "agent": services.agent_payload(room.agent),
        "updated_at": room.updated_at.isoformat(),
        "last_message": getattr(room, "last_message", "") or "",
        "last_message_id": getattr(room, "last_message_id", None) or 0,
        "last_is_agent": getattr(room, "last_is_agent", None),
        "last_message_at": last_message_at.isoformat() if last_message_at else None,
        "unread_count": unread_count,
        "has_unread": unread_count > 0,
    }


def _authorize_room(user, room):
    # Unified shared inbox: any active support agent/superadmin may handle any OPEN room.
    if room.status == ChatRoom.Status.OPEN and services.can_operate_chat(user):
        return
    if user.is_superuser or room.agent_id == user.pk:
        return
    raise PermissionDenied("این گفت‌وگو بسته شده و به اپراتور دیگری تخصیص یافته است.")


def _room_queryset():
    latest = ChatMessage.objects.filter(room=OuterRef("pk")).order_by("-created_at", "-pk")
    return ChatRoom.objects.select_related("user", "agent").annotate(
        last_message=Subquery(latest.values("body")[:1]),
        last_message_id=Subquery(latest.values("pk")[:1]),
        last_is_agent=Subquery(latest.values("is_agent")[:1]),
        last_message_at=Subquery(latest.values("created_at")[:1]),
        unread_count=Count("messages", filter=Q(messages__is_agent=False, messages__pk__gt=F("agent_last_read_message_id"))),
    )


@agent_required
@require_GET
def api_tickets(request):
    staff_reply = TicketReply.objects.filter(ticket=OuterRef("pk"), is_staff_reply=True)
    visible = (
        Ticket.objects.select_related("user")
        .exclude(status=Ticket.Status.CLOSED)
        .annotate(has_staff_reply=Exists(staff_reply))
    )
    if not request.user.is_superuser:
        visible = visible.filter(category=Ticket.Category.EXECUTIVE)
    tickets = list(visible.order_by("-created_at")[:100])
    read_ids = set(TicketRead.objects.filter(agent=request.user, ticket__in=tickets).values_list("ticket_id", flat=True))
    tickets.sort(key=lambda t: (t.pk in read_ids, bool(t.has_staff_reply), -t.created_at.timestamp()))
    return JsonResponse({
        "unread_count": visible.exclude(reads__agent=request.user).count(),
        "tickets": [
            {
                "id": t.pk,
                "subject": t.subject,
                "category": t.category,
                "status": t.status,
                "user": t.user.display_name,
                "unread": t.pk not in read_ids,
                "has_staff_reply": bool(t.has_staff_reply),
                "created_at": t.created_at.isoformat(),
            }
            for t in tickets
        ],
    })


@agent_required
@require_http_methods(["GET", "POST"])
def api_ticket_detail(request, pk):
    visible = Ticket.objects.select_related("user")
    if not request.user.is_superuser:
        visible = visible.filter(category=Ticket.Category.EXECUTIVE)
    ticket = get_object_or_404(visible, pk=pk)
    if request.method == "POST":
        if ticket.status == Ticket.Status.CLOSED:
            return JsonResponse({"ok": False, "text": "این تیکت بسته شده است."}, status=409)
        try:
            payload = json.loads(request.body or b"{}")
        except (ValueError, TypeError):
            payload = {}
        body = services.clean_plain_text(payload.get("body"), max_length=4000)
        if not body:
            return JsonResponse({"ok": False, "text": "متن پاسخ را وارد کنید."}, status=400)
        with transaction.atomic():
            TicketReply.objects.create(ticket=ticket, author=request.user,
                                       author_name=request.user.display_name,
                                       body=body, is_staff_reply=True)
            TicketRead.objects.get_or_create(ticket=ticket, agent=request.user)
            ticket.status = Ticket.Status.IN_PROGRESS
            ticket.save(update_fields=["status", "updated_at"])
        transaction.on_commit(lambda: notify_agents("ticket_reply", room_id=0))
        return JsonResponse({"ok": True})
    TicketRead.objects.get_or_create(ticket=ticket, agent=request.user)
    return JsonResponse({
        "ticket": {"id": ticket.pk, "subject": ticket.subject, "message": ticket.message,
                   "category": ticket.category, "status": ticket.status,
                   "user": ticket.user.display_name},
        "replies": [{"body": reply.body, "author": reply.author_name,
                     "is_staff_reply": reply.is_staff_reply,
                     "created_at": reply.created_at.isoformat()} for reply in ticket.replies.all()],
    })


@agent_required
@require_GET
def api_rooms(request):
    user = request.user
    expired_rooms = services.expire_idle_rooms()
    if expired_rooms:
        def broadcast_expired():
            for old_room_id, old_user_id, old_agent_id in expired_rooms:
                notify_room(old_room_id, {"type": "chat.closed", "reason": "expired"}, user_id=old_user_id)
                notify_agents("room_closed", room_id=old_room_id, agent_id=old_agent_id)
        transaction.on_commit(broadcast_expired)
    mine = (
        _room_queryset()
        .filter(agent=user, status=ChatRoom.Status.OPEN)
        .order_by("-updated_at")
    )
    queue = (
        _room_queryset()
        .filter(agent__isnull=True, status=ChatRoom.Status.OPEN, messages__isnull=False)
        .distinct()
        .order_by("created_at")
    )
    shared = (
        _room_queryset()
        .filter(agent__isnull=False, status=ChatRoom.Status.OPEN)
        .exclude(agent=user)
        .order_by("-updated_at")
    )
    recent = (
        _room_queryset()
        .filter(agent=user, status=ChatRoom.Status.CLOSED)
        .order_by("-updated_at")[:15]
    )
    mine_list, queue_list, shared_list = list(mine), list(queue), list(shared)

    def _sort_key(r):
        return (
            0 if (r.unread_count or 0) > 0 else (1 if r.last_is_agent is False else 2),
            -r.updated_at.timestamp(),
        )

    mine_list.sort(key=_sort_key)
    shared_list.sort(key=_sort_key)
    active_rooms = mine_list + queue_list + shared_list
    return JsonResponse(
        {
            "me": {"id": user.pk, "name": user.display_name},
            "mine": [_room_brief(r) for r in mine_list],
            "queue": [_room_brief(r) for r in queue_list],
            "shared": [_room_brief(r) for r in shared_list],
            "recent": [_room_brief(r) for r in recent],
            "unread_chat_count": sum(r.unread_count for r in active_rooms),
            "unread_rooms_count": sum(1 for r in active_rooms if (r.unread_count or 0) > 0),
            "awaiting_count": sum(1 for r in active_rooms if r.last_is_agent is False),
            "answered_count": sum(1 for r in mine_list if r.last_is_agent is True),
        }
    )


@agent_required
@require_http_methods(["GET", "POST"])
def api_room_detail(request, pk):
    room = get_object_or_404(_room_queryset(), pk=pk)
    _authorize_room(request.user, room)

    if request.method == "GET":
        messages_qs = list(reversed(list(room.messages.select_related("sender").order_by("-pk")[:300])))
        previous_read_id = room.agent_last_read_message_id
        mark_read = request.GET.get("mark_read") != "0"
        if mark_read and room.agent_id == request.user.pk:
            newest = max((m.pk for m in messages_qs if not m.is_agent), default=0)
            if newest > room.agent_last_read_message_id:
                ChatRoom.objects.filter(pk=room.pk).update(agent_last_read_message_id=newest)
                room.agent_last_read_message_id = newest
                room.unread_count = 0
        return JsonResponse(
            {
                "room": _room_brief(room),
                "messages": [services.serialize_message(m) for m in messages_qs],
                "last_read_message_id": previous_read_id,
                "can_reply": room.status == ChatRoom.Status.OPEN and not services.is_support_banned(room.user),
                "user_banned": services.is_support_banned(room.user),
            }
        )

    if request.content_type == "application/json":
        try:
            data = json.loads(request.body or b"{}")
        except (ValueError, TypeError):
            return JsonResponse({"ok": False, "text": "درخواست نامعتبر است."}, status=400)
        body = data.get("body") if isinstance(data, dict) else None
    else:
        body = request.POST.get("body")
    if not isinstance(body, str):
        return JsonResponse({"ok": False, "text": "متن پیام نامعتبر است."}, status=400)

    result = services.post_agent_message(
        request.user, room, body, ip=services.request_client_ip(request)
    )
    if not result["ok"]:
        status = 403 if result["code"] == "forbidden" else 400
        return JsonResponse({"ok": False, "code": result["code"], "text": result["text"]}, status=status)

    room_user_id = room.user_id

    def broadcast():
        notify_room(result["room_id"], {"type": "chat.message", "message": result["message"]}, user_id=room_user_id)
        if result.get("claimed") or result.get("agent_changed"):
            notify_room(result["room_id"], {"type": "chat.agent", "agent": result["agent"]}, user_id=room_user_id)
            notify_agents("room_claimed", room_id=result["room_id"], agent_id=request.user.pk)
        else:
            notify_agents("message", room_id=result["room_id"], agent_id=request.user.pk)
    transaction.on_commit(broadcast)
    return JsonResponse(
        {
            "ok": True,
            "message": result["message"],
            "agent": result["agent"],
            "claimed": result.get("claimed", False),
            "agent_changed": result.get("agent_changed", False),
        }
    )


@agent_required
@require_POST
def api_claim(request, pk):
    room = services.claim_room(request.user, pk)
    if room is None:
        return JsonResponse({"ok": False, "text": "این گفت‌وگو قابل پذیرش نیست."}, status=409)
    agent = services.agent_payload(request.user)
    room_user_id = room.user_id
    agent_id = request.user.pk

    def broadcast():
        notify_room(pk, {"type": "chat.agent", "agent": agent}, user_id=room_user_id)
        notify_agents("room_claimed", room_id=pk, agent_id=agent_id)

    transaction.on_commit(broadcast)
    return JsonResponse({"ok": True, "agent": agent})


@agent_required
@require_POST
def api_close(request, pk):
    room = services.close_room(request.user, pk)
    if room is None:
        return JsonResponse({"ok": False, "text": "این گفت‌وگو قابل بستن نیست."}, status=409)
    room_user_id = room.user_id
    agent_id = request.user.pk

    def broadcast():
        notify_room(pk, {"type": "chat.closed", "reason": "closed"}, user_id=room_user_id)
        notify_agents("room_closed", room_id=pk, agent_id=agent_id)

    transaction.on_commit(broadcast)
    return JsonResponse({"ok": True})


@agent_required
@require_POST
def api_ban(request, pk):
    room = get_object_or_404(ChatRoom.objects.select_related("user", "agent"), pk=pk)
    if not (
        (room.status == ChatRoom.Status.OPEN and services.can_operate_chat(request.user))
        or request.user.is_superuser
        or room.agent_id == request.user.pk
    ):
        raise PermissionDenied("این گفت‌وگو بسته شده و به اپراتور دیگری تخصیص یافته است.")
    target = room.user
    if target.is_superuser or target.is_staff:
        return JsonResponse({"ok": False, "text": "این حساب قابل مسدودسازی نیست."}, status=400)
    services.ban_user_from_support(target, actor=request.user, request=request)
    target_id = target.pk
    agent_id = request.user.pk

    def broadcast():
        notify_room(pk, {"type": "chat.closed", "reason": "banned"}, user_id=target_id)
        notify_agents("user_banned", room_id=pk, agent_id=agent_id)

    transaction.on_commit(broadcast)
    return JsonResponse({"ok": True})
