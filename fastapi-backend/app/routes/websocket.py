
import jwt

from bson import ObjectId
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.config.settings import JWT_SECRET_KEY, JWT_ALGORITHM
from app.services.order_service import get_order
from app.websockets.manager import manager

router = APIRouter(tags=["WebSocket"])

def authenticate(websocket: WebSocket) -> dict:
    """Return the active user for the ?token= JWT, or raise."""
    payload = jwt.decode(websocket.query_params.get("token", ""), JWT_SECRET_KEY,
                         algorithms=[JWT_ALGORITHM])
    user = websocket.app.state.database.users.find_one(
        {"_id": ObjectId(payload["sub"]), "isActive": {"$ne": False}})
    if not user:
        raise ValueError("User not found")
    return user


@router.websocket("/ws/updates")
async def live_feed(websocket: WebSocket):
    """Every change to any order this user may see (customer, restaurant, driver, admin)."""
    try:
        user = authenticate(websocket)
    except Exception:
        await websocket.close(code=1008)
        return

    await websocket.accept()
    manager.feeds[websocket] = user
    try:
        await websocket.send_json({"event": "connected"})
        while True:
            await websocket.receive_text()
    except Exception:
        pass
    finally:
        manager.feeds.pop(websocket, None)


@router.websocket("/ws/orders/{order_id}")
async def order_updates(websocket: WebSocket, order_id: str):
    try:
        user = authenticate(websocket)
        db = websocket.app.state.database

        # Verify that this user is allowed to access this order.
        order_id = str(get_order(db, order_id, user)["_id"])

    except Exception:
        await websocket.close(code=1008)
        return

    await manager.connect(order_id, websocket, user)

    try:
        await websocket.send_json({
            "event": "connected",
            "orderId": order_id,
            "message": "Real-time order tracking connected"
        })
        await websocket.send_json({
            "event": "order_updated",
            "orderId": order_id,
            "status": get_order(db, order_id, user)["status"],
        })
        while True:
            # Keep the connection alive.
            await websocket.receive_text()

    except WebSocketDisconnect:
        manager.disconnect(order_id, websocket)
    except Exception:
        manager.disconnect(order_id, websocket)
        
