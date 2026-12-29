from datetime import datetime, timezone
from fastapi import Depends
from app.dependencies.auth import get_current_user
from fastapi import APIRouter, Request, HTTPException, status
from pymongo.errors import DuplicateKeyError

from app.services import audit_service
from app.schemas.auth import RegisterRequest, LoginRequest
from app.services.auth_service import (
    hash_password,
    verify_password,
    create_access_token,
    serialize_user
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(data: RegisterRequest, request: Request):

    db = request.app.state.database
    users = db.users

    email = data.email.lower().strip()

    # Hash the password
    hashed_password = hash_password(data.password)

    user = {
        "name": data.name.strip(),
        "email": email,
        "password": hashed_password,
        "role": "customer",
        "isActive": True,
        "createdAt": datetime.now(timezone.utc)
    }

    try:
        result = users.insert_one(user)
    except DuplicateKeyError:
        raise HTTPException(
            status_code=409,
            detail="Email is already registered"
        )

    created_user = users.find_one({"_id": result.inserted_id})

    return {
        "success": True,
        "message": "Registration successful",
        "data": {
            "user": serialize_user(created_user)
        }
    }


@router.post("/login")
def login(data: LoginRequest, request: Request):

    db = request.app.state.database

    email = data.email.lower().strip()

    user = db.users.find_one({"email": email})

    if not user or not verify_password(
        data.password,
        user.get("password", "")
    ):
        audit_service.login_failed(db, user, "Wrong password" if user else "Unknown account")
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    if not user.get("isActive", True):
        audit_service.login_failed(db, user, "Account is blocked")
        raise HTTPException(
            status_code=403,
            detail="Your account is inactive"
        )

    token = create_access_token(
        str(user["_id"]),
        user["role"]
    )
    audit_service.record(db, "LOGIN_SUCCESS", user, "Account")

    return {
        "success": True,
        "message": "Login successful",
        "data": {
            "token": token,
            "user": serialize_user(user)
        }
    }


@router.get("/me")
def get_profile(user: dict = Depends(get_current_user)):
    return {
        "success": True,
        "message": "Profile retrieved",
        "data": {
            "user": serialize_user(user)
        }
    }