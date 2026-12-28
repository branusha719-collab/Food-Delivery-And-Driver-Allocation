from fastapi import WebSocket


class ConnectionManager:
    """Sockets grouped by channel: an order ID, or a user's live feed."""

    def __init__(self):
        self.active_connections: dict[str, list[WebSocket]] = {}
        self.feeds: dict[WebSocket, dict] = {}   # socket -> user

    async def connect(self, order_id: str, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.setdefault(order_id, []).append(websocket)

    def disconnect(self, order_id: str, websocket: WebSocket):
        if websocket in self.active_connections.get(order_id, []):
            self.active_connections[order_id].remove(websocket)
            if not self.active_connections[order_id]:
                del self.active_connections[order_id]

    async def broadcast(self, order_id: str, message: dict):
        for connection in list(self.active_connections.get(order_id, [])):
            try:
                await connection.send_json(message)
            except Exception:
                # A dropped client must not fail a request that already saved its change.
                self.disconnect(order_id, connection)


manager = ConnectionManager()
