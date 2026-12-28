from fastapi import APIRouter, Depends

from app.dependencies.auth import require_roles

router = APIRouter(
    prefix="/api/test",
    tags=["Role-Based Access Control"]
)


@router.get("/customer")
def customer_access(
    user: dict = Depends(require_roles("customer"))
):
    return {
        "success": True,
        "message": "Customer access granted",
        "data": {
            "userId": str(user["_id"]),
            "role": user["role"]
        }
    }


@router.get("/restaurant")
def restaurant_access(
    user: dict = Depends(require_roles("restaurant"))
):
    return {
        "success": True,
        "message": "Restaurant access granted",
        "data": {
            "userId": str(user["_id"]),
            "role": user["role"]
        }
    }


@router.get("/driver")
def driver_access(
    user: dict = Depends(require_roles("driver"))
):
    return {
        "success": True,
        "message": "Driver access granted",
        "data": {
            "userId": str(user["_id"]),
            "role": user["role"]
        }
    }


@router.get("/admin")
def admin_access(
    user: dict = Depends(require_roles("admin"))
):
    return {
        "success": True,
        "message": "Admin access granted",
        "data": {
            "userId": str(user["_id"]),
            "role": user["role"]
        }
    }