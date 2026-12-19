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
