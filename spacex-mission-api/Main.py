"""
Main.py

App entry point.

Features:
  - FastAPI app with two routers: /tasks and /spacex
  - PostgreSQL database connection (tables auto-created on startup)
  - Redis connection is tested on startup
  - New GET /health endpoint shows DB + Redis status
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.responses import JSONResponse

from Database import engine, Base
from Routes import tasks_router, spacex_router
from Cache import cache_status, get_redis


# Startup / shutdown 
@asynccontextmanager
async def lifespan(app: FastAPI):
    # PostgreSQL — create tables if they don't exist
    print("🚀 Starting up — creating PostgreSQL tables if needed...")
    Base.metadata.create_all(bind=engine)
    print("✅ PostgreSQL ready!")

    # Redis — test connection (app still works if Redis is down)
    print("🔴 Connecting to Redis...")
    get_redis()   # this prints ✅ or ⚠️ depending on result

    yield
    print("👋 Shutting down")


# App 
app = FastAPI(
    title="🚀 Mission Task Manager",
    description=(
        "Manage mission tasks backed by **PostgreSQL**, with optional links "
        "to real **SpaceX launches**. Responses are cached in **Redis**.\n\n"
        "### Quick workflow\n"
        "1. Browse `/spacex/launches` to find a flight number\n"
        "2. `POST /tasks/` with that `spacex_flight_no` to create a linked task\n"
        "3. Track progress by updating `status` via `PATCH /tasks/{id}`\n"
        "4. Hit `GET /tasks/{id}/launch` to see live launch details anytime\n\n"
        "Data source: [SpaceX API v3](https://docs.spacexdata.com)"
    ),
    version="2.0.0",
    lifespan=lifespan,
)

app.include_router(tasks_router)
app.include_router(spacex_router)


#  Health check
@app.get("/", tags=["Health"], summary="Health check")
def root():
    return JSONResponse({
        "status":  "ok",
        "message": "Mission Task Manager is live 🚀",
        "docs":    "/docs",
        "redoc":   "/redoc",
        "routes": {
            "tasks":  "/tasks",
            "spacex": "/spacex/launches",
        },
    })


@app.get("/health", tags=["Health"], summary="Detailed health — DB + Redis status")
def health():
    """
    Shows the health of every part of the system:
    - API status
    - Redis cache status (version, memory, hit/miss stats)
    """
    redis_info = cache_status()
    return JSONResponse({
        "api":   {"status": "ok", "version": "2.0.0"},
        "cache": redis_info,
    })


