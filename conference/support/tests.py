"""Unread support work, live delivery and abuse regression tests."""
import json

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from support import services
from support.models import ChatRoom, Ticket
from tests.helpers import make_student, make_user, seed


class UnreadWorkTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        cls.agent = make_user("unread_agent", User.Roles.SUPPORT_AGENT)
        cls.other = make_user("unread_other", User.Roles.SUPPORT_AGENT)
        cls.superadmin = make_user("unread_root", User.Roles.SUPERADMIN, is_staff=True, is_superuser=True)
        cls.student = make_student("unread_student")

    def test_ticket_counts_respect_category_and_read_receipts_per_agent(self):
        executive = Ticket.objects.create(user=self.student, subject="Question", message="Body")
        technical = Ticket.objects.create(user=self.student, category=Ticket.Category.TECHNICAL, subject="Bug", message="Body")
        self.client.force_login(self.agent)
        data = self.client.get(reverse("support:api_tickets")).json()
        self.assertEqual(data["unread_count"], 1)
        self.assertEqual([t["id"] for t in data["tickets"]], [executive.pk])
        detail = self.client.get(reverse("support:api_ticket_detail", args=[executive.pk]))
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(self.client.get(reverse("support:api_tickets")).json()["unread_count"], 0)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse("support:api_tickets")).json()["unread_count"], 1)
        self.assertEqual(self.client.get(reverse("support:api_ticket_detail", args=[technical.pk])).status_code, 404)
        self.client.force_login(self.superadmin)
        self.assertEqual(self.client.get(reverse("support:api_tickets")).json()["unread_count"], 2)
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(reverse("support:api_tickets")).status_code, 403)

    def test_chat_counts_track_unread_participant_messages_and_read_on_open(self):
        room = ChatRoom.objects.create(user=self.student, agent=self.agent)
        services.post_user_chat_message(self.student, "first")
        self.client.force_login(self.agent)
        rooms = self.client.get(reverse("support:api_rooms")).json()
        self.assertEqual(rooms["unread_chat_count"], 1)
        self.assertEqual(rooms["mine"][0]["unread_count"], 1)
        self.assertEqual(self.client.get(reverse("support:api_room_detail", args=[room.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("support:api_rooms")).json()["unread_chat_count"], 0)
        services.post_user_chat_message(self.student, "second")
        self.assertEqual(self.client.get(reverse("support:api_rooms")).json()["mine"][0]["unread_count"], 1)

    def test_panel_exposes_unread_counters_and_ticket_reply_controls(self):
        self.client.force_login(self.agent)
        html = self.client.get(reverse("support:panel")).content.decode()
        self.assertIn('id="agent-chat-unread"', html)
        self.assertIn('id="agent-ticket-unread"', html)
        self.assertIn('id="agent-ticket-reply-form"', html)
        self.assertIn('id="agent-toast-stack"', html)
        self.assertIn('id="agent-sound-toggle"', html)
        self.assertIn('id="agent-awaiting-count"', html)
        self.assertIn('id="agent-answered-count"', html)
        self.assertIn('id="agent-tickets-badge"', html)
        self.assertIn('id="agent-queue-badge"', html)
        self.assertIn('id="agent-mine-badge"', html)

    def test_rooms_sort_and_distinguish_unread_awaiting_and_answered(self):
        from support.models import ChatMessage

        student_answered = make_student("state_answered")
        student_awaiting = make_student("state_awaiting")
        student_unread = make_student("state_unread")

        r_answered = ChatRoom.objects.create(user=student_answered, agent=self.agent)
        m1 = ChatMessage.objects.create(
            room=r_answered, sender=student_answered,
            sender_name=student_answered.display_name, sender_username=student_answered.username,
            is_agent=False, body="s1",
        )
        r_answered.agent_last_read_message_id = m1.pk
        r_answered.save(update_fields=["agent_last_read_message_id"])
        self.assertTrue(services.post_agent_message(self.agent, r_answered, "a1")["ok"])

        r_awaiting = ChatRoom.objects.create(user=student_awaiting, agent=self.agent)
        m2 = ChatMessage.objects.create(
            room=r_awaiting, sender=student_awaiting,
            sender_name=student_awaiting.display_name, sender_username=student_awaiting.username,
            is_agent=False, body="s2",
        )
        r_awaiting.agent_last_read_message_id = m2.pk
        r_awaiting.save(update_fields=["agent_last_read_message_id"])

        r_unread = ChatRoom.objects.create(user=student_unread, agent=self.agent)
        m3 = ChatMessage.objects.create(
            room=r_unread, sender=student_unread,
            sender_name=student_unread.display_name, sender_username=student_unread.username,
            is_agent=False, body="s3",
        )

        self.client.force_login(self.agent)
        data = self.client.get(reverse("support:api_rooms")).json()
        self.assertEqual([r["id"] for r in data["mine"]], [r_unread.pk, r_awaiting.pk, r_answered.pk])
        self.assertEqual(data["unread_chat_count"], 1)
        self.assertEqual(data["unread_rooms_count"], 1)
        self.assertEqual(data["awaiting_count"], 2)
        self.assertEqual(data["answered_count"], 1)

        unread_item, awaiting_item, answered_item = data["mine"]
        self.assertTrue(unread_item["has_unread"])
        self.assertEqual(unread_item["last_message_id"], m3.pk)
        self.assertFalse(unread_item["last_is_agent"])
        self.assertIsNotNone(unread_item["last_message_at"])
        self.assertFalse(awaiting_item["has_unread"])
        self.assertFalse(awaiting_item["last_is_agent"])
        self.assertFalse(answered_item["has_unread"])
        self.assertTrue(answered_item["last_is_agent"])

        # Reading with mark_read=0 keeps unread state untouched (hidden tab)
        hidden = self.client.get(reverse("support:api_room_detail", args=[r_unread.pk]) + "?mark_read=0").json()
        self.assertEqual(hidden["room"]["unread_count"], 1)
        r_unread.refresh_from_db()
        self.assertEqual(r_unread.agent_last_read_message_id, 0)

        # Replying directly advances agent_last_read_message_id to newest user message
        self.assertTrue(services.post_agent_message(self.agent, r_unread, "reply")["ok"])
        r_unread.refresh_from_db()
        self.assertEqual(r_unread.agent_last_read_message_id, m3.pk)
        after_reply = self.client.get(reverse("support:api_rooms")).json()
        self.assertEqual(after_reply["unread_chat_count"], 0)
        self.assertEqual(after_reply["answered_count"], 2)

        # Follow-up message after reply returns previous cutoff on open and clears unread
        m4 = ChatMessage.objects.create(
            room=r_unread, sender=student_unread,
            sender_name=student_unread.display_name, sender_username=student_unread.username,
            is_agent=False, body="s4",
        )
        opened = self.client.get(reverse("support:api_room_detail", args=[r_unread.pk])).json()
        self.assertEqual(opened["last_read_message_id"], m3.pk)
        self.assertEqual(opened["room"]["unread_count"], 0)
        r_unread.refresh_from_db()
        self.assertEqual(r_unread.agent_last_read_message_id, m4.pk)

    def test_tickets_sort_unread_first_and_mark_read_and_staff_reply(self):
        from support.models import TicketRead

        replied = Ticket.objects.create(user=self.student, subject="Answered", message="Body")
        unread_new = Ticket.objects.create(user=self.student, subject="New", message="Body")
        self.client.force_login(self.agent)
        resp = self.client.post(
            reverse("support:api_ticket_detail", args=[replied.pk]),
            data=json.dumps({"body": "پاسخ داده شد"}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(TicketRead.objects.filter(ticket=replied, agent=self.agent).exists())
        detail = self.client.get(reverse("support:api_ticket_detail", args=[replied.pk])).json()
        self.assertTrue(detail["replies"][0]["is_staff_reply"])

        data = self.client.get(reverse("support:api_tickets")).json()
        self.assertEqual([t["id"] for t in data["tickets"]], [unread_new.pk, replied.pk])
        self.assertTrue(data["tickets"][0]["unread"])
        self.assertFalse(data["tickets"][0]["has_staff_reply"])
        self.assertFalse(data["tickets"][1]["unread"])
        self.assertTrue(data["tickets"][1]["has_staff_reply"])

    def test_ticket_reply_from_panel_keeps_category_gate(self):
        executive = Ticket.objects.create(user=self.student, subject="Help", message="Question")
        technical = Ticket.objects.create(user=self.student, category=Ticket.Category.TECHNICAL, subject="Bug", message="Question")
        self.client.force_login(self.agent)
        denied = self.client.post(reverse("support:api_ticket_detail", args=[technical.pk]),
                                  data=json.dumps({"body": "No"}), content_type="application/json")
        self.assertEqual(denied.status_code, 404)
        reply = self.client.post(reverse("support:api_ticket_detail", args=[executive.pk]),
                                 data=json.dumps({"body": "پاسخ"}), content_type="application/json")
        self.assertEqual(reply.status_code, 200)
        self.assertEqual(executive.replies.get().body, "پاسخ")

    def test_agent_reply_broadcasts_only_after_database_commit(self):
        from unittest.mock import patch
        room = ChatRoom.objects.create(user=self.student, agent=self.agent)
        self.client.force_login(self.agent)
        with patch("support.views.notify_room") as notify:
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.post(reverse("support:api_room_detail", args=[room.pk]),
                    data=json.dumps({"body": "درود"}), content_type="application/json")
                self.assertEqual(response.status_code, 200)
                notify.assert_not_called()
            notify.assert_called_once()
        self.assertEqual(notify.call_args.args[1]["type"], "chat.message")

    def test_closed_ticket_cannot_be_replied_to(self):
        ticket = Ticket.objects.create(user=self.student, subject="Done", message="Body",
                                       status=Ticket.Status.CLOSED)
        self.client.force_login(self.agent)
        response = self.client.post(reverse("support:api_ticket_detail", args=[ticket.pk]),
            data=json.dumps({"body": "Later"}), content_type="application/json")
        self.assertEqual(response.status_code, 409)
        self.assertFalse(ticket.replies.exists())

    def test_new_ticket_emits_agent_notification_after_commit(self):
        from unittest.mock import patch
        with patch("support.realtime.notify_agents") as notify:
            with self.captureOnCommitCallbacks(execute=True):
                services.create_ticket(self.student, category=Ticket.Category.EXECUTIVE,
                                       subject="Question", message="Body")
        notify.assert_called_once()
        self.assertEqual(notify.call_args.args[0], "ticket_new")

    def test_agent_chat_messages_are_rate_limited_without_penalizing_participant(self):
        room = ChatRoom.objects.create(user=self.student, agent=self.agent)
        for i in range(services.CHAT_RATE_LIMIT_PER_MIN):
            self.assertTrue(services.post_agent_message(self.agent, room, f"reply {i}")["ok"])
        rejected = services.post_agent_message(self.agent, room, "one too many")
        self.assertEqual(rejected["code"], "rate_limit")
        self.assertTrue(services.post_user_chat_message(self.student, "hello")["ok"])

    def test_chat_history_no_store_after_filter_and_latest_window(self):
        from support.models import ChatMessage

        self.client.force_login(self.student)
        room = ChatRoom.objects.create(user=self.student, agent=self.agent)
        msgs = [
            ChatMessage.objects.create(
                room=room,
                sender=self.student,
                sender_name=self.student.display_name,
                sender_username=self.student.username,
                is_agent=False,
                body=f"m{i}",
            )
            for i in range(205)
        ]
        full = self.client.get(reverse("support:chat_history"))
        self.assertEqual(full.status_code, 200)
        self.assertIn("no-store", full["Cache-Control"])
        full_data = full.json()
        self.assertEqual(len(full_data["messages"]), 200)
        self.assertEqual(full_data["messages"][0]["body"], "m5")
        self.assertEqual(full_data["messages"][-1]["body"], "m204")

        inc = self.client.get(reverse("support:chat_history"), {"after": msgs[202].pk})
        self.assertEqual(inc.status_code, 200)
        self.assertEqual([m["body"] for m in inc.json()["messages"]], ["m203", "m204"])

    def test_chat_send_http_fallback_auth_and_broadcast(self):
        from unittest.mock import patch

        anon = self.client.post(
            reverse("support:chat_send"),
            data=json.dumps({"body": "hi"}),
            content_type="application/json",
        )
        self.assertEqual(anon.status_code, 401)

        self.client.force_login(self.student)
        with patch("support.views.notify_room") as notify_room, patch("support.views.notify_agents") as notify_agents:
            with self.captureOnCommitCallbacks(execute=True):
                res = self.client.post(
                    reverse("support:chat_send"),
                    data=json.dumps({"body": "پیام از HTTP"}),
                    content_type="application/json",
                )
        self.assertEqual(res.status_code, 200)
        payload = res.json()
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["message"]["body"], "پیام از HTTP")
        notify_room.assert_called_once()
        self.assertEqual(notify_room.call_args.kwargs["user_id"], self.student.pk)
        notify_agents.assert_called_once()

        self.student.is_support_banned = True
        self.student.save(update_fields=["is_support_banned"])
        banned = self.client.post(
            reverse("support:chat_send"),
            data=json.dumps({"body": "blocked"}),
            content_type="application/json",
        )
        self.assertEqual(banned.status_code, 403)

    def test_widget_and_panel_include_bumped_live_chat_assets(self):
        self.client.force_login(self.student)
        home = self.client.get("/")
        self.assertContains(home, "support/chat.js?v=5")
        self.assertContains(home, "support/chat.css?v=4")
        self.assertContains(home, reverse("support:chat_send"))
        self.assertContains(home, "data-csrf-token=")

        self.client.force_login(self.agent)
        panel = self.client.get(reverse("support:panel"))
        self.assertContains(panel, "support/support.css?v=2")
        self.assertContains(panel, "support/panel.js?v=4")
        self.assertContains(panel, 'id="agent-shared"')


from django.test import TransactionTestCase, override_settings


@override_settings(CHANNEL_LAYERS={"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}})
class LiveChatDeliveryTests(TransactionTestCase):
    def setUp(self):
        seed()
        self.agent = make_user("live_agent", User.Roles.SUPPORT_AGENT)
        self.student = make_student("live_student")

    def test_user_socket_opened_before_room_receives_admin_reply_once(self):
        from asgiref.sync import async_to_sync
        from channels.db import database_sync_to_async
        from channels.testing import WebsocketCommunicator
        from support.consumers import UserChatConsumer

        async def app(scope, receive, send):
            scope = dict(scope, user=self.student)
            await UserChatConsumer.as_asgi()(scope, receive, send)

        self.client.force_login(self.agent)

        async def scenario():
            # Connect BEFORE any room exists in DB (simulating idle or second tab)
            comm = WebsocketCommunicator(app, "/ws/support/chat/")
            connected, _ = await comm.connect()
            self.assertTrue(connected)
            ready = await comm.receive_json_from()
            self.assertIsNone(ready["room_id"])

            # Room gets created from another tab / HTTP fallback
            created = await database_sync_to_async(services.post_user_chat_message)(self.student, "از تب دوم")
            room_id = created["room_id"]
            await database_sync_to_async(services.claim_room)(self.agent, room_id)

            # Admin replies via HTTP endpoint
            response = await database_sync_to_async(self.client.post)(
                reverse("support:api_room_detail", args=[room_id]),
                data=json.dumps({"body": "پاسخ فوری بدون رفرش"}),
                content_type="application/json",
            )
            self.assertEqual(response.status_code, 200)
            event = await comm.receive_json_from(timeout=2)
            self.assertEqual(event["type"], "chat.message")
            self.assertEqual(event["message"]["body"], "پاسخ فوری بدون رفرش")
            # Ensure no duplicate copy arrives
            self.assertTrue(await comm.receive_nothing(timeout=0.15))
            await comm.disconnect()

        async_to_sync(scenario)()

    def test_http_fallback_send_delivers_live_to_agent_and_user(self):
        from asgiref.sync import async_to_sync
        from channels.db import database_sync_to_async
        from channels.testing import WebsocketCommunicator
        from support.consumers import AgentInboxConsumer, UserChatConsumer

        async def agent_app(scope, receive, send):
            scope = dict(scope, user=self.agent)
            await AgentInboxConsumer.as_asgi()(scope, receive, send)

        async def user_app(scope, receive, send):
            scope = dict(scope, user=self.student)
            await UserChatConsumer.as_asgi()(scope, receive, send)

        self.client.force_login(self.student)

        async def scenario():
            a_comm = WebsocketCommunicator(agent_app, "/ws/support/agent/")
            self.assertTrue((await a_comm.connect())[0])
            await a_comm.receive_json_from()

            u_comm = WebsocketCommunicator(user_app, "/ws/support/chat/")
            self.assertTrue((await u_comm.connect())[0])
            await u_comm.receive_json_from()

            resp = await database_sync_to_async(self.client.post)(
                reverse("support:chat_send"),
                data=json.dumps({"body": "پیام جایگزین"}),
                content_type="application/json",
            )
            self.assertEqual(resp.status_code, 200)
            u_ev = await u_comm.receive_json_from(timeout=2)
            self.assertEqual(u_ev["type"], "chat.message")
            self.assertEqual(u_ev["message"]["body"], "پیام جایگزین")
            self.assertTrue(await u_comm.receive_nothing(timeout=0.15))

            a_ev = await a_comm.receive_json_from(timeout=2)
            self.assertEqual(a_ev["type"], "inbox.event")
            self.assertEqual(a_ev["event"]["kind"], "message")

            await u_comm.disconnect()
            await a_comm.disconnect()

        async_to_sync(scenario)()
