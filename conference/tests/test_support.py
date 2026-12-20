"""Tests for the support ticketing page, live chat, RBAC and anti-spam rules."""
import json
from datetime import timedelta

from asgiref.sync import async_to_sync
from channels.db import database_sync_to_async
from channels.layers import get_channel_layer
from channels.testing import WebsocketCommunicator
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory, TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from audit.models import AuditLog
from support import services
from support.admin import TicketAdmin
from support.consumers import AgentInboxConsumer, UserChatConsumer
from support.models import ChatMessage, ChatRoom, SupportAgentStatus, Ticket
from tests.helpers import PASSWORD, make_staff_admin, make_student, make_user, seed

TEST_CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}


def make_agent(username, **extra):
    extra.setdefault("first_name", "اپراتور")
    extra.setdefault("last_name", username)
    return make_user(username, User.Roles.SUPPORT_AGENT, **extra)


def _ticket_post(client, category="executive", subject="سوال", message="متن درخواست"):
    return client.post(
        reverse("support:contact"),
        {"category": category, "subject": subject, "message": message},
    )


# ---------------------------------------------------------------------------
# Ticketing + RBAC (synchronous HTTP)
# ---------------------------------------------------------------------------
from tests.helpers import without_interactive_challenge

@without_interactive_challenge
class SupportTicketTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.user = make_student("s1", first_name="سارا", last_name="احمدی")
        cls.other = make_student("s2")
        cls.agent = make_agent("a1")
        cls.superadmin = make_user(
            "root", User.Roles.SUPERADMIN, is_staff=True, is_superuser=True
        )
        cls.student_admin = make_staff_admin(
            "padmin", User.Roles.STUDENT_ADMIN, "student_admins"
        )

    def test_contact_page_guest_sees_login_prompt(self):
        resp = self.client.get(reverse("support:contact"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "ورود دانشجویان")
        self.assertNotContains(resp, 'name="csrfmiddlewaretoken"')

    def test_guest_ticket_post_redirects_to_login(self):
        resp = _ticket_post(self.client)
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/student/login/", resp["Location"])
        self.assertFalse(Ticket.objects.exists())

    def test_logged_in_user_creates_ticket_and_sees_it(self):
        self.client.force_login(self.user)
        resp = _ticket_post(
            self.client, category="technical", subject="باگ صفحه", message="صفحه خطا می‌دهد"
        )
        self.assertEqual(resp.status_code, 302)
        ticket = Ticket.objects.get()
        self.assertEqual(ticket.user, self.user)
        self.assertEqual(ticket.category, Ticket.Category.TECHNICAL)
        self.assertEqual(ticket.ip_address, "127.0.0.1")
        self.assertTrue(
            AuditLog.objects.filter(event=AuditLog.Event.SUPPORT_TICKET, user=self.user).exists()
        )
        page = self.client.get(reverse("support:contact"))
        self.assertContains(page, "باگ صفحه")

    def test_ticket_rate_limit_two_per_hour(self):
        self.client.force_login(self.user)
        _ticket_post(self.client, subject="اول")
        _ticket_post(self.client, subject="دوم")
        resp = _ticket_post(self.client, subject="سوم")
        self.assertEqual(Ticket.objects.filter(user=self.user).count(), 2)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "حداکثر دو تیکت")

    def test_ticket_rate_limit_per_ip_across_users(self):
        for i in range(2):
            client = self.client_class()
            client.force_login(make_student(f"ip_{i}"))
            _ticket_post(client, subject=f"t{i}")
        client = self.client_class()
        client.force_login(make_student("ip_extra"))
        resp = _ticket_post(client, subject="سوم")
        self.assertEqual(Ticket.objects.count(), 2)
        self.assertContains(resp, "حداکثر دو تیکت")

    def test_form_validation_rejects_blank_fields(self):
        self.client.force_login(self.user)
        resp = self.client.post(
            reverse("support:contact"), {"category": "technical", "subject": "", "message": ""}
        )
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Ticket.objects.exists())

    def test_banned_user_cannot_open_ticket(self):
        self.user.is_support_banned = True
        self.user.save()
        self.client.force_login(self.user)
        _ticket_post(self.client)
        self.assertFalse(Ticket.objects.exists())
        page = self.client.get(reverse("support:contact"))
        self.assertContains(page, "مسدود شده است")

    def test_stored_xss_is_escaped_on_contact_page(self):
        self.client.force_login(self.user)
        _ticket_post(
            self.client,
            subject="<script>alert(1)</script>",
            message="<img src=x onerror=alert(1)>",
        )
        page = self.client.get(reverse("support:contact"))
        self.assertContains(page, "&lt;script&gt;alert(1)&lt;/script&gt;")
        self.assertNotContains(page, "<script>alert(1)</script>")
        self.assertNotContains(page, "<img src=x onerror=alert(1)>")

    def test_clean_plain_text_strips_control_chars(self):
        self.assertEqual(services.clean_plain_text("a\x00b\tc\r\nd"), "ab\tc\nd")
        self.assertEqual(len(services.clean_plain_text("x" * 5000)), services.MAX_CHAT_LENGTH)

    def test_contact_page_has_no_widget_for_guests_and_widget_for_users(self):
        page = self.client.get(reverse("support:contact"))
        self.assertContains(page, "support-chat-root")
        self.assertContains(page, 'data-authenticated="0"')
        self.client.force_login(self.user)
        page = self.client.get(reverse("support:contact"))
        self.assertContains(page, 'data-authenticated="1"')
        self.assertContains(page, "support/chat.js")

    def test_technical_tickets_only_superadmin_sees_in_admin(self):
        tech = Ticket.objects.create(
            user=self.user, category=Ticket.Category.TECHNICAL, subject="t", message="m"
        )
        execu = Ticket.objects.create(
            user=self.user, category=Ticket.Category.EXECUTIVE, subject="e", message="m"
        )
        model_admin = TicketAdmin(Ticket, None)
        rf = RequestFactory()

        req_student_admin = rf.get("/")
        req_student_admin.user = self.student_admin
        qs = model_admin.get_queryset(req_student_admin)
        self.assertIn(execu, qs)
        self.assertNotIn(tech, qs)

        req_root = rf.get("/")
        req_root.user = self.superadmin
        qs_root = model_admin.get_queryset(req_root)
        self.assertIn(tech, qs_root)
        self.assertIn(execu, qs_root)

    def test_student_admin_can_create_support_agent(self):
        self.client.force_login(self.student_admin)
        resp = self.client.post(
            reverse("student_admin:support_agents"),
            {
                "username": "agent_new",
                "first_name": "نیما",
                "last_name": "کریمی",
                "email": "n@example.com",
                "password1": "Str0ng-Passw0rd!",
                "password2": "Str0ng-Passw0rd!",
            },
        )
        self.assertEqual(resp.status_code, 302)
        agent = User.objects.get(username="agent_new")
        self.assertEqual(agent.role, User.Roles.SUPPORT_AGENT)
        self.assertFalse(agent.is_staff)
        self.assertFalse(agent.is_superuser)
        self.assertTrue(
            AuditLog.objects.filter(
                event=AuditLog.Event.ADMIN_ADD, object_repr__contains="agent_new"
            ).exists()
        )

    def test_student_cannot_create_support_agent(self):
        self.client.force_login(self.user)
        resp = self.client.post(
            reverse("student_admin:support_agents"),
            {
                "username": "agent_bad",
                "password1": "Str0ng-Passw0rd!",
                "password2": "Str0ng-Passw0rd!",
            },
        )
        # Non-staff users are bounced by the admin site (redirect or 403).
        self.assertIn(resp.status_code, (302, 403))
        self.assertFalse(User.objects.filter(username="agent_bad").exists())


# ---------------------------------------------------------------------------
# Live chat routing, presence, privacy and moderation
# ---------------------------------------------------------------------------
@without_interactive_challenge
class SupportChatTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.user = make_student("chatter", first_name="مینا", last_name="تقی‌زاده")
        cls.agent = make_agent("op1", first_name="رضا", last_name="مرادی")

    def test_support_agent_login_and_student_blocked(self):
        resp = self.client.post(
            reverse("support:login"),
            {"username": self.agent.username, "password": PASSWORD},
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp["Location"], reverse("support:panel"))
        self.client.logout()
        resp = self.client.post(
            reverse("support:login"),
            {"username": self.user.username, "password": PASSWORD},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)
        # other portals reject the support agent
        resp = self.client.post(
            reverse("student:login"),
            {"username": self.agent.username, "password": PASSWORD},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_panel_access_control(self):
        resp = self.client.get(reverse("support:panel"))
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/support/login/", resp["Location"])
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("support:panel")).status_code, 403)
        self.client.force_login(self.agent)
        self.assertEqual(self.client.get(reverse("support:panel")).status_code, 200)

    def test_support_agent_has_no_other_management_access(self):
        self.client.force_login(self.agent)
        self.assertNotEqual(self.client.get("/reviewer/admin/").status_code, 200)
        self.assertNotEqual(self.client.get("/student/admin/").status_code, 200)
        self.assertEqual(self.client.get("/reviewer/").status_code, 404)

    def test_least_busy_online_agent_assignment(self):
        agent_a = make_agent("aa")
        agent_b = make_agent("bb")
        services.touch_agent_online(agent_a)
        services.touch_agent_online(agent_b)
        ChatRoom.objects.create(user=make_student("u0"), agent=agent_a)
        room = services.get_or_create_open_room(make_student("u1"))
        self.assertEqual(room.agent, agent_b)

    def test_offline_agent_not_assigned(self):
        make_agent("cc")
        room = services.get_or_create_open_room(make_student("u2"))
        self.assertIsNone(room.agent)

    def test_stale_presence_is_not_assigned(self):
        agent = make_agent("dd")
        services.touch_agent_online(agent)
        SupportAgentStatus.objects.filter(user=agent).update(
            is_online=True, last_seen_at=timezone.now() - timedelta(seconds=999)
        )
        room = services.get_or_create_open_room(make_student("u3"))
        self.assertIsNone(room.agent)

    def test_online_superadmin_can_be_assigned(self):
        root = make_user(
            "root2", User.Roles.SUPERADMIN, is_staff=True, is_superuser=True, last_name="مدیر"
        )
        services.touch_agent_online(root)
        room = services.get_or_create_open_room(make_student("u4"))
        self.assertEqual(room.agent, root)

    def test_post_user_chat_message_logs_audit_and_identity(self):
        services.touch_agent_online(self.agent)
        res = services.post_user_chat_message(self.user, "سلام <b>تست</b>", ip="10.0.0.5")
        self.assertTrue(res["ok"])
        self.assertEqual(res["agent"]["name"], "رضا مرادی")
        msg = ChatMessage.objects.get()
        self.assertEqual(msg.sender_name, "مینا تقی‌زاده")
        self.assertEqual(msg.sender_username, "chatter")
        self.assertFalse(msg.is_agent)
        self.assertEqual(msg.sender_ip, "10.0.0.5")
        audit = AuditLog.objects.get(event=AuditLog.Event.SUPPORT_CHAT)
        self.assertEqual(audit.details["sender_username"], "chatter")
        self.assertEqual(audit.details["sender_name"], "مینا تقی‌زاده")
        self.assertEqual(audit.details["agent_name"], "رضا مرادی")
        self.assertIn("created_at", services.serialize_message(msg))

    def test_chat_rate_limit_per_user(self):
        for i in range(services.CHAT_RATE_LIMIT_PER_MIN):
            self.assertTrue(services.post_user_chat_message(self.user, f"m{i}")["ok"])
        res = services.post_user_chat_message(self.user, "یکی بیشتر")
        self.assertFalse(res["ok"])
        self.assertEqual(res["code"], "rate_limit")

    def test_chat_rate_limit_per_ip_across_users(self):
        for i in range(services.CHAT_RATE_LIMIT_PER_MIN):
            services.post_user_chat_message(make_student(f"ipa{i}"), f"m{i}", ip="10.1.1.1")
        res = services.post_user_chat_message(make_student("ipa_x"), "m", ip="10.1.1.1")
        self.assertEqual(res["code"], "rate_limit")

    def test_message_truncated_to_max_length(self):
        res = services.post_user_chat_message(make_student("long"), "x" * 5000)
        self.assertTrue(res["ok"])
        self.assertEqual(len(res["message"]["body"]), services.MAX_CHAT_LENGTH)

    def test_banned_user_message_rejected(self):
        banned = make_student("ban1")
        banned.is_support_banned = True
        banned.save()
        res = services.post_user_chat_message(banned, "سلام")
        self.assertEqual(res["code"], "banned")
        self.assertTrue(res.get("close"))

    def test_agent_reply_claim_and_ban(self):
        services.touch_agent_online(self.agent)
        res = services.post_user_chat_message(self.user, "کمک")
        room = ChatRoom.objects.get(pk=res["room_id"])
        self.assertEqual(room.agent, self.agent)
        reply = services.post_agent_message(self.agent, room, "حتماً", ip="10.2.2.2")
        self.assertTrue(reply["ok"])
        self.assertTrue(reply["message"]["is_agent"])
        self.assertEqual(reply["message"]["sender_name"], "رضا مرادی")
        services.ban_user_from_support(self.user, actor=self.agent)
        self.user.refresh_from_db()
        room.refresh_from_db()
        self.assertTrue(self.user.is_support_banned)
        self.assertEqual(room.status, ChatRoom.Status.CLOSED)
        self.assertTrue(AuditLog.objects.filter(event=AuditLog.Event.SUPPORT_BAN).exists())
        # banned user cannot continue
        self.assertEqual(services.post_user_chat_message(self.user, "باز هم")["code"], "banned")

    def test_agent_brief_hides_sensitive_fields(self):
        services.touch_agent_online(self.agent)
        private_user = make_student(
            "priv",
            email="secret@example.com",
            phone="09121234567",
            first_name="پریا",
            last_name="نوری",
        )
        services.post_user_chat_message(private_user, "سلام")
        self.client.force_login(self.agent)
        resp = self.client.get(reverse("support:api_rooms"))
        data = resp.json()
        self.assertEqual(len(data["mine"]), 1)
        self.assertEqual(data["mine"][0]["user"], {"display_name": "پریا نوری", "username": "priv"})
        raw = json.dumps(data)
        self.assertNotIn("secret@example.com", raw)
        self.assertNotIn("09121234567", raw)
        room_id = data["mine"][0]["id"]
        detail = self.client.get(reverse("support:api_room_detail", args=[room_id]))
        self.assertEqual(detail.status_code, 200)
        self.assertNotIn("secret@example.com", json.dumps(detail.json()))

    def test_shared_inbox_allows_fastest_online_agent_and_blocks_non_agents(self):
        other_agent = make_agent("op2")
        room = ChatRoom.objects.create(user=self.user, agent=self.agent)
        ChatMessage.objects.create(
            room=room, sender=self.user, sender_name="مینا", sender_username="chatter", body="سوال فوری"
        )
        # Non-agents are still strictly blocked
        for outsider in (
            self.user,
            make_staff_admin("creator_no_chat", User.Roles.CREATOR_ADMIN, "creator_admins"),
        ):
            self.client.force_login(outsider)
            self.assertEqual(
                self.client.get(reverse("support:api_room_detail", args=[room.pk])).status_code, 403
            )
            self.assertEqual(
                self.client.post(
                    reverse("support:api_room_detail", args=[room.pk]),
                    data=json.dumps({"body": "نفوذ"}),
                    content_type="application/json",
                ).status_code,
                403,
            )

        # Second online agent sees the room in shared pool and can reply first (takes ownership)
        self.client.force_login(other_agent)
        listing = self.client.get(reverse("support:api_rooms")).json()
        self.assertEqual([r["id"] for r in listing["shared"]], [room.pk])
        self.assertEqual(
            self.client.get(reverse("support:api_room_detail", args=[room.pk])).status_code, 200
        )
        resp = self.client.post(
            reverse("support:api_room_detail", args=[room.pk]),
            data=json.dumps({"body": "من سریع‌تر پاسخ دادم"}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        payload = resp.json()
        self.assertTrue(payload["ok"])
        self.assertTrue(payload["agent_changed"])
        self.assertEqual(payload["agent"]["id"], other_agent.pk)
        room.refresh_from_db()
        self.assertEqual(room.agent, other_agent)
        self.assertEqual(ChatMessage.objects.filter(room=room, is_agent=True).count(), 1)

        # Once closed, another agent who does not own the room cannot access or reopen it
        self.assertEqual(self.client.post(reverse("support:api_close", args=[room.pk])).status_code, 200)
        self.client.force_login(self.agent)
        self.assertEqual(
            self.client.get(reverse("support:api_room_detail", args=[room.pk])).status_code, 403
        )
        self.assertEqual(self.client.post(reverse("support:api_claim", args=[room.pk])).status_code, 409)
        self.assertEqual(self.client.post(reverse("support:api_close", args=[room.pk])).status_code, 409)
        self.assertEqual(self.client.post(reverse("support:api_ban", args=[room.pk])).status_code, 403)

    def test_idle_chat_auto_closes_after_one_hour_and_reroutes_to_least_busy(self):
        agent_busy = make_agent("busy1")
        agent_free = make_agent("free1")
        services.touch_agent_online(agent_busy)
        services.touch_agent_online(agent_free)
        old_room = ChatRoom.objects.create(user=self.user, agent=agent_busy)
        ChatMessage.objects.create(
            room=old_room, sender=self.user, sender_name="مینا", sender_username="chatter", body="قدیمی"
        )
        ChatRoom.objects.filter(pk=old_room.pk).update(
            updated_at=timezone.now() - timedelta(minutes=65)
        )
        # Keep agent_busy busier with another active room
        ChatRoom.objects.create(user=make_student("other_busy"), agent=agent_busy)

        self.client.force_login(self.user)
        hist = self.client.get(reverse("support:chat_history")).json()
        self.assertTrue(hist["expired"])
        self.assertIsNone(hist["room_id"])
        old_room.refresh_from_db()
        self.assertEqual(old_room.status, ChatRoom.Status.CLOSED)

        # Sending again creates a fresh room assigned to the least-busy online agent
        new_msg = self.client.post(
            reverse("support:chat_send"),
            data=json.dumps({"body": "پیام جدید بعد از یک ساعت"}),
            content_type="application/json",
        )
        self.assertEqual(new_msg.status_code, 200)
        payload = new_msg.json()
        self.assertNotEqual(payload["room_id"], old_room.pk)
        self.assertEqual(payload["agent"]["id"], agent_free.pk)

    def test_agent_avatar_endpoint_security_and_delivery(self):
        import io
        from django.core.files.base import ContentFile
        from PIL import Image

        buf = io.BytesIO()
        Image.new("RGB", (32, 32), (2, 132, 199)).save(buf, format="WEBP")
        self.agent.avatar.save("agent.webp", ContentFile(buf.getvalue()), save=True)
        try:
            url = services.agent_avatar_url(self.agent)
            self.assertTrue(url.startswith("/support/agent-avatar/"))
            # Anonymous denied
            self.assertEqual(self.client.get(url).status_code, 403)
            # Logged-in chat user receives hardened WebP
            self.client.force_login(self.user)
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp["Content-Type"], "image/webp")
            self.assertEqual(resp["X-Content-Type-Options"], "nosniff")
            self.assertIn("sandbox", resp["Content-Security-Policy"])
            self.assertIn("no-store", resp["Cache-Control"])
            # Forged token and non-agent token return 404
            self.assertEqual(
                self.client.get(reverse("support:agent_avatar", args=["bad-token"])).status_code, 404
            )
            student_token = services.agent_avatar_token(self.user)
            self.assertEqual(
                self.client.get(reverse("support:agent_avatar", args=[student_token])).status_code, 404
            )
            # Payload includes avatar URL on agent and agent message
            payload = services.agent_payload(self.agent)
            self.assertEqual(payload["avatar_url"], url)
            room = ChatRoom.objects.create(user=self.user, agent=self.agent)
            sent = services.post_agent_message(self.agent, room, "پاسخ با عکس")
            self.assertEqual(sent["message"]["sender_avatar_url"], url)
        finally:
            self.agent.avatar.delete(save=False)

    def test_chat_history_is_private_and_requires_login(self):
        first, second = make_student("h1"), make_student("h2")
        services.post_user_chat_message(first, "راز اول")
        self.assertEqual(self.client.get(reverse("support:chat_history")).status_code, 401)
        self.client.force_login(second)
        data = self.client.get(reverse("support:chat_history")).json()
        self.assertEqual(data["messages"], [])
        self.client.force_login(first)
        data = self.client.get(reverse("support:chat_history")).json()
        self.assertEqual(len(data["messages"]), 1)
        self.assertEqual(data["messages"][0]["body"], "راز اول")

    def test_agent_claims_queued_room_then_replies(self):
        queued_user = make_student("queue1")
        res = services.post_user_chat_message(queued_user, "کسی هست؟")
        self.assertIsNone(res["agent"])
        self.client.force_login(self.agent)
        rooms = self.client.get(reverse("support:api_rooms")).json()
        self.assertEqual(len(rooms["queue"]), 1)
        rid = rooms["queue"][0]["id"]
        self.assertEqual(self.client.post(reverse("support:api_claim", args=[rid])).status_code, 200)
        resp = self.client.post(
            reverse("support:api_room_detail", args=[rid]),
            data=json.dumps({"body": "سلام، هستم"}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        payload = resp.json()
        self.assertEqual(payload["message"]["body"], "سلام، هستم")
        self.assertEqual(payload["agent"]["name"], self.agent.display_name)
        self.assertEqual(ChatRoom.objects.get(pk=rid).agent, self.agent)

    def test_agent_cannot_ban_staff_or_superuser(self):
        admin = make_staff_admin("adm_x", User.Roles.STUDENT_ADMIN, "student_admins")
        room = ChatRoom.objects.create(user=admin, agent=self.agent)
        self.client.force_login(self.agent)
        resp = self.client.post(reverse("support:api_ban", args=[room.pk]))
        self.assertEqual(resp.status_code, 400)
        admin.refresh_from_db()
        self.assertFalse(admin.is_support_banned)

    def test_agent_ban_api_blocks_user_and_closes_room(self):
        services.touch_agent_online(self.agent)
        res = services.post_user_chat_message(self.user, "اسپم")
        room_id = res["room_id"]
        self.client.force_login(self.agent)
        resp = self.client.post(reverse("support:api_ban", args=[room_id]))
        self.assertEqual(resp.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_support_banned)
        self.assertEqual(ChatRoom.objects.get(pk=room_id).status, ChatRoom.Status.CLOSED)


# ---------------------------------------------------------------------------
# WebSocket consumers (Channels)
# ---------------------------------------------------------------------------
def chat_app_for(user):
    async def app(scope, receive, send):
        scope = dict(scope)
        scope["user"] = user
        scope["headers"] = []
        scope["client"] = ("127.0.0.1", 50000)
        await UserChatConsumer.as_asgi()(scope, receive, send)

    return app


def agent_app_for(user):
    async def app(scope, receive, send):
        scope = dict(scope)
        scope["user"] = user
        scope["headers"] = []
        scope["client"] = ("127.0.0.1", 50001)
        await AgentInboxConsumer.as_asgi()(scope, receive, send)

    return app


@override_settings(CHANNEL_LAYERS=TEST_CHANNEL_LAYERS)
class SupportRealtimeTests(TransactionTestCase):
    def setUp(self):
        seed()
        self.user = make_student("wsuser", first_name="ندا", last_name="سعیدی")
        self.agent = make_agent("wsagent", first_name="کامران", last_name="بهرامی")

    def test_user_ws_sends_message_and_receives_broadcast(self):
        async def scenario():
            comm = WebsocketCommunicator(chat_app_for(self.user), "/ws/support/chat/")
            connected, _ = await comm.connect()
            self.assertTrue(connected)
            ready = await comm.receive_json_from()
            self.assertEqual(ready["type"], "chat.ready")
            await comm.send_json_to({"type": "message", "body": "سلام اپراتور"})
            events = []
            for _ in range(3):
                event = await comm.receive_json_from()
                events.append(event["type"])
                if event["type"] == "chat.message":
                    break
            self.assertIn("chat.message", events)
            self.assertEqual(event["message"]["body"], "سلام اپراتور")
            self.assertFalse(event["message"]["is_agent"])
            await comm.disconnect()

        async_to_sync(scenario)()
        msg = ChatMessage.objects.get()
        self.assertEqual(msg.sender_name, "ندا سعیدی")
        self.assertEqual(msg.sender_username, "wsuser")
        self.assertTrue(AuditLog.objects.filter(event=AuditLog.Event.SUPPORT_CHAT).exists())

    def test_ws_rate_limit_returns_error_event(self):
        room = ChatRoom.objects.create(user=self.user)
        now = timezone.now()
        for i in range(services.CHAT_RATE_LIMIT_PER_MIN):
            msg = ChatMessage.objects.create(
                room=room,
                sender=self.user,
                sender_name="ندا",
                sender_username="wsuser",
                body=f"m{i}",
            )
            ChatMessage.objects.filter(pk=msg.pk).update(created_at=now)

        async def scenario():
            comm = WebsocketCommunicator(chat_app_for(self.user), "/ws/support/chat/")
            await comm.connect()
            await comm.receive_json_from()
            await comm.send_json_to({"type": "message", "body": "یکی بیشتر"})
            event = await comm.receive_json_from()
            self.assertEqual(event["type"], "chat.error")
            self.assertEqual(event["code"], "rate_limit")
            await comm.disconnect()

        async_to_sync(scenario)()

    def test_banned_user_ws_rejected(self):
        self.user.is_support_banned = True
        self.user.save()

        async def scenario():
            comm = WebsocketCommunicator(chat_app_for(self.user), "/ws/support/chat/")
            connected, code = await comm.connect()
            self.assertFalse(connected)
            self.assertEqual(code, 4403)

        async_to_sync(scenario)()

    def test_unauthenticated_ws_rejected(self):
        async def scenario():
            comm = WebsocketCommunicator(chat_app_for(AnonymousUser()), "/ws/support/chat/")
            connected, code = await comm.connect()
            self.assertFalse(connected)
            self.assertEqual(code, 4401)

        async_to_sync(scenario)()

    def test_non_agent_cannot_connect_agent_inbox(self):
        async def scenario():
            comm = WebsocketCommunicator(agent_app_for(self.user), "/ws/support/agent/")
            connected, code = await comm.connect()
            self.assertFalse(connected)
            self.assertEqual(code, 4401)

        async_to_sync(scenario)()

    def test_agent_inbox_marks_online_and_receives_events(self):
        async def scenario():
            agent_comm = WebsocketCommunicator(agent_app_for(self.agent), "/ws/support/agent/")
            connected, _ = await agent_comm.connect()
            self.assertTrue(connected)
            ready = await agent_comm.receive_json_from()
            self.assertEqual(ready["type"], "agent.ready")

            user_comm = WebsocketCommunicator(chat_app_for(self.user), "/ws/support/chat/")
            await user_comm.connect()
            await user_comm.receive_json_from()
            await user_comm.send_json_to({"type": "message", "body": "پیام جدید"})

            # room gets created and auto-assigned to the online agent first
            first = await user_comm.receive_json_from()
            self.assertEqual(first["type"], "chat.ready")
            self.assertEqual(first["agent"]["name"], "کامران بهرامی")
            second = await user_comm.receive_json_from()
            self.assertEqual(second["type"], "chat.message")

            inbox = await agent_comm.receive_json_from()
            self.assertEqual(inbox["type"], "inbox.event")
            self.assertEqual(inbox["event"]["kind"], "message")
            self.assertEqual(inbox["event"]["room_id"], first["room_id"])

            await user_comm.disconnect()
            await agent_comm.disconnect()

        async_to_sync(scenario)()
        self.assertTrue(ChatRoom.objects.get(user=self.user).agent_id == self.agent.pk)
        status_obj = SupportAgentStatus.objects.get(user=self.agent)
        self.assertFalse(status_obj.is_online)  # disconnect clears presence

    def test_agent_reply_reaches_user_socket(self):
        services.post_user_chat_message(self.user, "در صف")  # no online agent yet
        room = ChatRoom.objects.get(user=self.user)

        async def scenario():
            user_comm = WebsocketCommunicator(chat_app_for(self.user), "/ws/support/chat/")
            await user_comm.connect()
            ready = await user_comm.receive_json_from()
            self.assertEqual(ready["room_id"], room.pk)
            self.assertIsNone(ready["agent"])

            await database_sync_to_async(services.claim_room)(self.agent, room.pk)
            layer = get_channel_layer()
            await layer.group_send(
                f"support_room_{room.pk}",
                {"type": "chat.agent", "agent": services.agent_payload(self.agent)},
            )
            event = await user_comm.receive_json_from()
            self.assertEqual(event["type"], "chat.agent")
            self.assertEqual(event["agent"]["name"], "کامران بهرامی")

            result = await database_sync_to_async(services.post_agent_message)(
                self.agent, room, "پاسخ اپراتور"
            )
            await layer.group_send(
                f"support_room_{room.pk}",
                {"type": "chat.message", "message": result["message"]},
            )
            event = await user_comm.receive_json_from()
            self.assertEqual(event["type"], "chat.message")
            self.assertTrue(event["message"]["is_agent"])
            self.assertEqual(event["message"]["body"], "پاسخ اپراتور")
            self.assertEqual(event["message"]["sender_name"], "کامران بهرامی")
            await user_comm.disconnect()

        async_to_sync(scenario)()


    def test_http_agent_reply_is_delivered_to_user_without_refresh(self):
        services.post_user_chat_message(self.user, "سلام")
        room = services.open_room_for(self.user)
        services.claim_room(self.agent, room.pk)
        self.client.force_login(self.agent)

        async def scenario():
            comm = WebsocketCommunicator(chat_app_for(self.user), "/ws/support/chat/")
            connected, _ = await comm.connect()
            self.assertTrue(connected)
            await comm.receive_json_from()
            response = await database_sync_to_async(self.client.post)(
                reverse("support:api_room_detail", args=[room.pk]),
                data=json.dumps({"body": "پاسخ زنده"}), content_type="application/json",
            )
            self.assertEqual(response.status_code, 200)
            event = await comm.receive_json_from(timeout=2)
            self.assertEqual(event["type"], "chat.message")
            self.assertEqual(event["message"]["body"], "پاسخ زنده")
            await comm.disconnect()

        async_to_sync(scenario)()

class ChatWidgetSettingsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        from django.core.management import call_command

        call_command("setup_groups")
        cls.creator = make_staff_admin("creator-chat", User.Roles.CREATOR_ADMIN, "creator_admins")
        cls.student = make_student("student-chat")

    def test_creator_admin_can_open_and_update_chat_settings(self):
        from content.models import ChatWidgetSettings

        self.client.force_login(self.creator)
        changelist = self.client.get(reverse("creator_admin:content_chatwidgetsettings_changelist"))
        self.assertRedirects(
            changelist,
            reverse("creator_admin:content_chatwidgetsettings_change", args=[1]),
        )

        resp = self.client.post(
            reverse("creator_admin:content_chatwidgetsettings_change", args=[1]),
            {
                "is_enabled": "on",
                "default_theme": ChatWidgetSettings.Theme.TEAL,
                "allow_theme_toggle": "on",
                "launcher_size": ChatWidgetSettings.LauncherSize.SMALL,
                "robot_animations": "on",
                "title": "چت هوشمند سفارشی",
                "subtitle_connecting": "در حال وصل شدن…",
                "subtitle_waiting": "منتظر بمانید…",
                "subtitle_agent_prefix": "اپراتور:",
                "welcome_message": "خوش آمدید!",
                "input_placeholder": "سوال خود را بنویسید",
                "send_button_label": "بفرست",
                "theme_toggle_label": "تم",
                "guest_prompt": "لطفاً وارد شوید",
                "contact_link_label": "تماس با ما",
                "quick_replies": "سوال اول\nسوال دوم",
                "bg_color": "#111827",
                "header_bg_color": "#0F766E",
                "header_text_color": "#FFFFFF",
                "border_color": "#2DD4BF",
                "accent_color": "#14B8A6",
                "accent_text_color": "#042F2E",
                "agent_bubble_bg_color": "#1E293B",
                "agent_bubble_text_color": "#F8FAFC",
                "chip_bg_color": "#134E4A",
                "chip_text_color": "#CCFBF1",
                "chip_border_color": "#5EEAD4",
            },
        )
        self.assertEqual(resp.status_code, 302)
        cfg = ChatWidgetSettings.load()
        self.assertEqual(cfg.title, "چت هوشمند سفارشی")
        self.assertEqual(cfg.default_theme, ChatWidgetSettings.Theme.TEAL)
        self.assertEqual(cfg.launcher_px, 88)
        self.assertEqual(cfg.quick_reply_list, ["سوال اول", "سوال دوم"])

    def test_widget_renders_robot_avatar_and_cms_settings(self):
        from content.models import ChatWidgetSettings

        cfg = ChatWidgetSettings.load()
        cfg.title = "دستیار اختصاصی کنفرانس"
        cfg.default_theme = ChatWidgetSettings.Theme.TEAL
        cfg.quick_replies = "پرسش تست اول\nپرسش تست دوم"
        cfg.save()

        self.client.force_login(self.student)
        page = self.client.get(reverse("support:contact"))
        self.assertContains(page, "bot-svg-element")
        self.assertContains(page, "دستیار اختصاصی کنفرانس")
        self.assertContains(page, "chat-theme-teal")
        self.assertContains(page, "پرسش تست اول")
        self.assertContains(page, "پرسش تست دوم")

    def test_widget_hidden_when_disabled_in_cms(self):
        from content.models import ChatWidgetSettings

        cfg = ChatWidgetSettings.load()
        cfg.is_enabled = False
        cfg.save()

        page = self.client.get(reverse("support:contact"))
        self.assertNotContains(page, "support-chat-root")

    def test_student_cannot_access_creator_chat_settings(self):
        self.client.force_login(self.student)
        resp = self.client.get(reverse("creator_admin:content_chatwidgetsettings_changelist"))
        self.assertIn(resp.status_code, (302, 403))

    def test_default_quick_replies_empty_and_management_links_hidden_from_public_menu(self):
        from content.models import ChatWidgetSettings

        cfg = ChatWidgetSettings.load()
        self.assertEqual(cfg.quick_reply_list, [])

        home = self.client.get(reverse("content:home"))
        self.assertEqual(home.status_code, 200)
        self.assertNotContains(home, "support-chat-chip")
        self.assertNotContains(home, "/student/admin/")
        self.assertNotContains(home, "/reviewer/admin/")
        self.assertNotContains(home, "/creator/admin/")
        self.assertNotContains(home, "/creator/login/")
        self.assertContains(home, "/student/login/")
        self.assertContains(home, "/professor/login/")
        self.assertNotContains(home, "/reviewer/login/")
        self.assertContains(home, 'href="/contact/"')
