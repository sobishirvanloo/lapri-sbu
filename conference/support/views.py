"""Support ticketing page, live-chat widget API and the support-agent panel."""
import functools
import json

from django.contrib import messages
from django.contrib.auth.views import LoginView, LogoutView, redirect_to_login
from django.core.exceptions import PermissionDenied
from django.db.models import OuterRef, Subquery
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from accounts.models import User
from accounts.views import BasePasswordChangeView
from content.views import public_context
from support import services
from support.forms import SupportLoginForm, TicketForm
from support.models import ChatMessage, ChatRoom, Ticket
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


@require_GET
def chat_history(request):
    if not request.user.is_authenticated:
        return JsonResponse({"detail": "login_required"}, status=401)
    user = request.user
    if services.is_support_banned(user):
        return JsonResponse({"banned": True, "room_id": None, "agent": None, "messages": []})
    room = services.open_room_for(user)
    if room is None:
        return JsonResponse({"room_id": None, "agent": None, "messages": []})
    messages_qs = room.messages.all()[:200]
    return JsonResponse(
        {
            "room_id": room.pk,
            "agent": services.agent_payload(room.agent),
            "messages": [services.serialize_message(m) for m in messages_qs],
        }
    )


# ---------------------------------------------------------------------------
# Agent panel JSON API
# ---------------------------------------------------------------------------
def _user_brief(user):
    # Privacy: agents only ever see display name and username.
    return {"display_name": user.display_name, "username": user.username}


def _room_brief(room):
    return {
        "id": room.pk,
        "user": _user_brief(room.user),
        "status": room.status,
        "agent": services.agent_payload(room.agent),
        "updated_at": room.updated_at.isoformat(),
        "last_message": getattr(room, "last_message", "") or "",
    }


def _authorize_room(user, room):
    if user.is_superuser or room.agent_id == user.pk:
        return
    if room.agent_id is None and room.status == ChatRoom.Status.OPEN:
        return
    raise PermissionDenied("این گفت‌وگو به اپراتور دیگری تخصیص یافته است.")


def _room_queryset():
    last_body = (
        ChatMessage.objects.filter(room=OuterRef("pk"))
        .order_by("-created_at", "-pk")
        .values("body")[:1]
    )
    return ChatRoom.objects.select_related("user", "agent").annotate(last_message=Subquery(last_body))


@agent_required
@require_GET
def api_rooms(request):
    user = request.user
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
    recent = (
        _room_queryset()
        .filter(agent=user, status=ChatRoom.Status.CLOSED)
        .order_by("-updated_at")[:15]
    )
    return JsonResponse(
        {
            "me": {"id": user.pk, "name": user.display_name},
            "mine": [_room_brief(r) for r in mine],
            "queue": [_room_brief(r) for r in queue],
            "recent": [_room_brief(r) for r in recent],
        }
    )


@agent_required
@require_http_methods(["GET", "POST"])
def api_room_detail(request, pk):
    room = get_object_or_404(_room_queryset(), pk=pk)
    _authorize_room(request.user, room)

    if request.method == "GET":
        messages_qs = room.messages.all()[:300]
        return JsonResponse(
            {
                "room": _room_brief(room),
                "messages": [services.serialize_message(m) for m in messages_qs],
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

    notify_room(result["room_id"], {"type": "chat.message", "message": result["message"]})
    if result.get("claimed"):
        notify_room(result["room_id"], {"type": "chat.agent", "agent": result["agent"]})
        notify_agents("room_claimed", room_id=result["room_id"], agent_id=request.user.pk)
    return JsonResponse(
        {
            "ok": True,
            "message": result["message"],
            "agent": result["agent"],
            "claimed": result.get("claimed", False),
        }
    )


@agent_required
@require_POST
def api_claim(request, pk):
    room = services.claim_room(request.user, pk)
    if room is None:
        return JsonResponse({"ok": False, "text": "این گفت‌وگو قابل پذیرش نیست."}, status=409)
    agent = services.agent_payload(request.user)
    notify_room(pk, {"type": "chat.agent", "agent": agent})
    notify_agents("room_claimed", room_id=pk, agent_id=request.user.pk)
    return JsonResponse({"ok": True, "agent": agent})


@agent_required
@require_POST
def api_close(request, pk):
    room = services.close_room(request.user, pk)
    if room is None:
        return JsonResponse({"ok": False, "text": "این گفت‌وگو قابل بستن نیست."}, status=409)
    notify_room(pk, {"type": "chat.closed"})
    notify_agents("room_closed", room_id=pk, agent_id=request.user.pk)
    return JsonResponse({"ok": True})


@agent_required
@require_POST
def api_ban(request, pk):
    room = get_object_or_404(ChatRoom.objects.select_related("user", "agent"), pk=pk)
    if not (request.user.is_superuser or room.agent_id == request.user.pk):
        raise PermissionDenied("این گفت‌وگو به اپراتور دیگری تخصیص یافته است.")
    target = room.user
    if target.is_superuser or target.is_staff:
        return JsonResponse({"ok": False, "text": "این حساب قابل مسدودسازی نیست."}, status=400)
    services.ban_user_from_support(target, actor=request.user, request=request)
    notify_room(pk, {"type": "chat.closed"})
    notify_agents("user_banned", room_id=pk, agent_id=request.user.pk)
    return JsonResponse({"ok": True})
