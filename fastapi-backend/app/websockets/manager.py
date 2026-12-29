from fastapi import WebSocket


class ConnectionManager:
    """Open sockets and their users, for one order or for a user's live feed.

    broadcast_order_update in routes/orders.py sends the messages.
    """

    def __init__(self):
        self.active_connections: dict[str, dict[WebSocket, dict]] = {}
        self.feeds: dict[WebSocket, dict] = {}   # socket -> user

    async def connect(self, order_id: str, websocket: WebSocket, user: dict):
        await websocket.accept()
        self.active_connections.setdefault(order_id, {})[websocket] = user

    def disconnect(self, order_id: str, websocket: WebSocket):
        watchers = self.active_connections.get(order_id, {})
        watchers.pop(websocket, None)
        if not watchers:
            self.active_connections.pop(order_id, None)


manager = ConnectionManager()
