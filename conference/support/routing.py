"""WebSocket URL routes for the live support chat."""
from django.urls import path

from support import consumers

websocket_urlpatterns = [
    path("ws/support/chat/", consumers.UserChatConsumer.as_asgi()),
    path("ws/support/agent/", consumers.AgentInboxConsumer.as_asgi()),
]
