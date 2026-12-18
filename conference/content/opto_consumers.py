"""Real-time WebSocket consumer for live Opto-Mouse Maze Top-3 & leaderboard broadcasts."""
from channels.generic.websocket import AsyncJsonWebsocketConsumer

OPTO_MAZE_GROUP = "opto_maze_live"


class OptoMazeConsumer(AsyncJsonWebsocketConsumer):
    """Broadcasts live Top-3 podium & per-level leaderboard updates to viewers."""

    async def connect(self):
        if self.channel_layer is not None:
            await self.channel_layer.group_add(OPTO_MAZE_GROUP, self.channel_name)
        await self.accept()

    async def disconnect(self, code):
        if self.channel_layer is not None:
            await self.channel_layer.group_discard(OPTO_MAZE_GROUP, self.channel_name)

    async def receive_json(self, content, **kwargs):
        # Viewers only receive server-pushed leaderboard broadcasts (no client mutations over WS).
        if isinstance(content, dict) and content.get("type") == "ping":
            await self.send_json({"type": "pong"})

    async def leaderboard_update(self, event):
        await self.send_json({
            "type": "leaderboard_update",
            "top3": event.get("top3", []),
            "leaderboard": event.get("leaderboard", []),
            "per_level": event.get("per_level", {}),
            "replay_available": event.get("replay_available", {}),
        })
