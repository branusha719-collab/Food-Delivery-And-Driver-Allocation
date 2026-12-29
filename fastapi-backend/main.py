import json
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException
from app.routes.fairness import router as fairness_router
from app.routes.role_test import router as role_test_router
from app.routes.restaurants import router as restaurants_router
from app.routes.websocket import router as websocket_router
from app.database.connection import (
    connect_to_mongodb,
    close_mongodb_connection,
    get_database
)

from app.routes.analytics import router as analytics_router
from app.routes.audit import router as audit_router
from app.routes.auth import router as auth_router
from app.routes.data import router as data_router
from app.routes.drivers import router as drivers_router
from app.routes.genai import router as genai_router
from app.routes.ml import router as ml_router
from app.routes.orders import router as orders_router
from app.routes.records import router as records_router
from app.routes.reports import router as reports_router
from app.routes.simulation import router as simulation_router
from app.routes.users import router as users_router
from app.ml.dispatch.backend_adapter import get_cached_ml_service
from app.services import weather


@asynccontextmanager
async def lifespan(app: FastAPI):
    connect_to_mongodb()

    db = get_database()

    # Enforce unique email addresses
    db.users.create_index("email", unique=True)

    db.reviews.create_index("orderId", unique=True)
    db.orders.create_index([("customerId", 1), ("createdAt", -1)])
    db.orders.create_index([("restaurantId", 1), ("status", 1), ("createdAt", -1)])
    db.orders.create_index([("driverId", 1), ("status", 1)])
    db.driver_assignments.create_index([("orderId", 1), ("status", 1)])
    db.driver_assignments.create_index([("driverId", 1), ("updatedAt", -1)])
    db.driver_assignments.create_index([("decision.candidates.driverId", 1), ("assignedAt", -1)])
    db.dispatch_questions.create_index([("status", 1), ("askedAt", -1)])

    db.orders.create_index("createdAt")
    db.audit_logs.create_index("at")
    db.reports.create_index([("restaurantId", 1), ("generatedAt", -1)])
    db.uploads.create_index("createdAt")
    db.uploaded_orders.create_index([("restaurantId", 1), ("orderId", 1)], unique=True)

    app.state.database = db

    # One shared copy, so the first order doesn't wait for the model files.
    ml_service = get_cached_ml_service()
    ml_service.preload()
    app.state.ml_service = ml_service
    weather.refresh_if_old()        # so the first order doesn't wait for it

    yield

    close_mongodb_connection()


app = FastAPI(
    title="Food Delivery and Driver Allocation API",
    description="Backend API for the food delivery management system",
    version="1.0.0",
    lifespan=lifespan
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        o.strip() for o in os.getenv(
            "CLIENT_ORIGIN", "http://localhost:5173,http://localhost:5174").split(",")
    ],
    allow_methods=["*"],
    allow_headers=["*"],
)


# Consistent error response format. Starlette's HTTPException also covers FastAPI's own.
@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "success": False,
            "message": str(exc.detail),
            "errorCode": getattr(exc, "error_code", f"HTTP_{exc.status_code}"),
            "data": None
        },
        headers=exc.headers
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError
):
    # The rejected value is left out: it can be a password, or something JSON cannot hold (NaN).
    errors = [{key: error[key] for key in ("type", "loc", "msg")} for error in exc.errors()]
    content = {
        "success": False,
        "message": "Invalid input data",
        "errorCode": "VALIDATION_ERROR",
        "data": errors
    }
    # json.dumps escapes broken unicode, which JSONResponse cannot send.
    return Response(json.dumps(content), status_code=422, media_type="application/json")


app.include_router(auth_router)
app.include_router(role_test_router)

app.include_router(restaurants_router)
app.include_router(orders_router)
app.include_router(records_router)
app.include_router(users_router)
app.include_router(drivers_router)
app.include_router(ml_router)
app.include_router(genai_router)
app.include_router(simulation_router)
app.include_router(websocket_router)
app.include_router(analytics_router)
app.include_router(data_router)
app.include_router(reports_router)
app.include_router(audit_router)
app.include_router(fairness_router)


@app.get("/")
def home():
    return {
        "message": "Food Delivery Backend is running!",
        "status": "success"
    }


@app.get("/health")
def health_check():
    return {"status": "healthy"}


@app.get("/health/db")
def database_health(request: Request):
    db = request.app.state.database
    db.command("ping")

    return {
        "status": "connected",
        "database": db.name
    }
