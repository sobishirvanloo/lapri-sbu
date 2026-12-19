"""WebSocket consumers for the live support chat."""
from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from support import services
from support.realtime import AGENT_INBOX_GROUP, agent_group, room_group, user_group


class UserChatConsumer(AsyncJsonWebsocketConsumer):
    """The logged-in participant side of one open chat room."""

    room_id = None
    user = None

    async def connect(self):
        user = self.scope.get("user")
        if user is None or not user.is_authenticated or not user.is_active:
            await self.close(code=4401)
            return
        if services.is_support_banned(user):
            await self.close(code=4403)
            return
        self.user = user
        self._sent_msg_ids = []
        self._sent_msg_set = set()
        self._last_agent_id = object()
        await self.channel_layer.group_add(user_group(user.pk), self.channel_name)
        snapshot = await database_sync_to_async(services.open_room_snapshot)(user)
        if snapshot:
            self.room_id = snapshot["room_id"]
            await self.channel_layer.group_add(room_group(self.room_id), self.channel_name)
            agent = snapshot.get("agent")
            self._last_agent_id = agent.get("id") if agent else None
        await self.accept()
        await self.send_json(
            {
                "type": "chat.ready",
                "room_id": self.room_id,
                "agent": snapshot["agent"] if snapshot else None,
            }
        )

    async def disconnect(self, code):
        if self.room_id:
            await self.channel_layer.group_discard(room_group(self.room_id), self.channel_name)
        if self.user is not None:
            await self.channel_layer.group_discard(user_group(self.user.pk), self.channel_name)

    async def receive_json(self, content, **kwargs):
        if not isinstance(content, dict):
            return
        if content.get("type") == "ping":
            await self.send_json({"type": "pong"})
            return
        body = content.get("body")
        if not isinstance(body, str):
            return
        ip = services.scope_client_ip(self.scope)
        result = await database_sync_to_async(services.post_user_chat_message)(self.user, body, ip)
        if not result["ok"]:
            await self.send_json({"type": "chat.error", "code": result["code"], "text": result["text"]})
            if result.get("close"):
                await self.close(code=4403)
            return

        for old_room_id, old_user_id, old_agent_id in result.get("expired_rooms") or ():
            await self.channel_layer.group_send(
                AGENT_INBOX_GROUP,
                {"type": "inbox.event", "event": {"kind": "room_closed", "room_id": old_room_id, "agent_id": old_agent_id}},
            )
        room_id = result["room_id"]
        agent = result.get("agent")
        if room_id != self.room_id:
            if self.room_id:
                await self.channel_layer.group_discard(room_group(self.room_id), self.channel_name)
            self.room_id = room_id
            await self.channel_layer.group_add(room_group(room_id), self.channel_name)
            self._last_agent_id = agent.get("id") if agent else None
            await self.send_json({"type": "chat.ready", "room_id": room_id, "agent": agent})
        elif result.get("agent_changed"):
            self._last_agent_id = agent.get("id") if agent else None
            await self.send_json({"type": "chat.agent", "agent": agent})

        payload = {"type": "chat.message", "message": result["message"]}
        await self.channel_layer.group_send(room_group(room_id), payload)
        await self.channel_layer.group_send(user_group(self.user.pk), payload)
        agent_info = agent or {}
        await self.channel_layer.group_send(
            AGENT_INBOX_GROUP,
            {"type": "inbox.event", "event": {"kind": "message", "room_id": room_id, "agent_id": agent_info.get("id")}},
        )

    async def chat_message(self, event):
        msg = event["message"]
        msg_id = msg.get("id") if isinstance(msg, dict) else None
        if msg_id is not None:
            if msg_id in self._sent_msg_set:
                return
            self._sent_msg_set.add(msg_id)
            self._sent_msg_ids.append(msg_id)
            if len(self._sent_msg_ids) > 250:
                self._sent_msg_set.discard(self._sent_msg_ids.pop(0))
        await self.send_json({"type": "chat.message", "message": msg})

    async def chat_agent(self, event):
        agent = event.get("agent")
        agent_id = agent.get("id") if isinstance(agent, dict) else None
        if agent_id == self._last_agent_id:
            return
        self._last_agent_id = agent_id
        await self.send_json({"type": "chat.agent", "agent": agent})

    async def chat_closed(self, event):
        if self.room_id:
            await self.channel_layer.group_discard(room_group(self.room_id), self.channel_name)
            self.room_id = None
            self._last_agent_id = None
        await self.send_json({"type": "chat.closed", "reason": event.get("reason", "closed")})


class AgentInboxConsumer(AsyncJsonWebsocketConsumer):
    """Support agent presence + notifications for new chat activity."""

    user = None

    async def connect(self):
        user = self.scope.get("user")
        if user is None or not services.can_operate_chat(user):
            await self.close(code=4401)
            return
        self.user = user
        await database_sync_to_async(services.touch_agent_online)(user)
        await self.channel_layer.group_add(AGENT_INBOX_GROUP, self.channel_name)
        await self.channel_layer.group_add(agent_group(user.pk), self.channel_name)
        await self.accept()
        await self.send_json({"type": "agent.ready"})

    async def disconnect(self, code):
        if self.user is not None:
            await database_sync_to_async(services.touch_agent_online)(self.user, online=False)
            await self.channel_layer.group_discard(AGENT_INBOX_GROUP, self.channel_name)
            await self.channel_layer.group_discard(agent_group(self.user.pk), self.channel_name)

    async def receive_json(self, content, **kwargs):
        if isinstance(content, dict) and content.get("type") == "ping":
            await database_sync_to_async(services.touch_agent_online)(self.user)
            await self.send_json({"type": "pong"})

    async def inbox_event(self, event):
        await self.send_json({"type": "inbox.event", "event": event["event"]})
