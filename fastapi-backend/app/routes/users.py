from fastapi import APIRouter, Depends, Query, Request

from app.dependencies.auth import get_current_user, require_roles
from app.schemas.records import ProfileUpdate, Role, UserCreate, UserUpdate
from app.services import audit_service, user_service
from app.services.auth_service import hash_password, verify_password
from app.utils.common import paginate, success
from app.utils.errors import ApiError

router = APIRouter(prefix="/api/users", tags=["Users"])
admin_only = require_roles("admin")


@router.get("/me")
def my_profile(user: dict = Depends(get_current_user)):
    return success("Profile retrieved", user_service.view(user))


@router.put("/me")
def update_my_profile(data: ProfileUpdate, request: Request,
                      user: dict = Depends(get_current_user)):
    changes = {"name": data.name} if data.name else {}
    if data.password:
        if not verify_password(data.currentPassword or "", user.get("password", "")):
            raise ApiError(400, "Current password is incorrect", "WRONG_PASSWORD")
        changes["password"] = hash_password(data.password)
    db = request.app.state.database
    updated = user_service.update(db, user, changes)
    audit_service.user_changed(db, user, user, updated)
    return success("Profile updated", user_service.view(updated))


@router.get("")
def list_users(request: Request, role: Role | None = None, page: int = Query(1, ge=1),
               limit: int = Query(10, ge=1, le=100), user: dict = Depends(admin_only)):
    items, pagination = paginate(request.app.state.database.users,
                                 {"role": role} if role else {}, page, limit, "createdAt", "desc")
    return success("Users retrieved",
                   {"items": [user_service.view(u) for u in items], "pagination": pagination})


@router.post("", status_code=201)
def create_user(data: UserCreate, request: Request, user: dict = Depends(admin_only)):
    created = user_service.create(request.app.state.database, data.model_dump())
    return success("User created", user_service.view(created))


@router.get("/{user_id}")
def get_user(user_id: str, request: Request, user: dict = Depends(admin_only)):
    return success("User retrieved",
                   user_service.view(user_service.find(request.app.state.database, user_id)))


@router.put("/{user_id}")
def update_user(user_id: str, data: UserUpdate, request: Request,
                user: dict = Depends(admin_only)):
    db = request.app.state.database
    target = user_service.find(db, user_id)
    if target["_id"] == user["_id"] and (data.isActive is False or data.role not in (None, "admin")):
        raise ApiError(409, "You cannot remove your own admin access", "SELF_LOCKOUT")
    updated = user_service.update(db, target, data.model_dump())
    audit_service.user_changed(db, user, target, updated)
    return success("User updated", user_service.view(updated))


@router.delete("/{user_id}")
def delete_user(user_id: str, request: Request, user: dict = Depends(admin_only)):
    """Deactivates the account, so past orders keep a valid reference."""
    db = request.app.state.database
    target = user_service.find(db, user_id)
    if target["_id"] == user["_id"]:
        raise ApiError(409, "You cannot delete your own account", "SELF_LOCKOUT")
    user_service.update(db, target, {"isActive": False})
    audit_service.record(db, "USER_DELETED", user, audit_service.user_label(target))
    return success("User deactivated", None)
