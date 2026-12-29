"""
WANDER-AI – Feature 1 Backend Entry Point
("What Can I Do Right Now?" – Real-Time Context Engine)
"""

from datetime import datetime, timezone
import os

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from routes.activities import router as activities_router
from routes.auth import router as auth_router
from routes.belagavi_preview import router as belagavi_preview_router
from routes.crowd_predictor import router as crowd_predictor_router
from routes.live_crowd import router as live_crowd_router
from routes.recommendations import router as recommendations_router
from routes.venue_recommendations import router as venue_recommendations_router

# Load variables from a local .env file if one exists (safe no-op if missing).
load_dotenv()

APP_TITLE = os.getenv("APP_NAME", "WANDER-AI – Feature 1: Real-Time Context Engine")
APP_VERSION = os.getenv("APP_VERSION", "0.1.0")
ENVIRONMENT = os.getenv("ENVIRONMENT", "development")

DEFAULT_CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]


def get_cors_origins() -> list[str]:
    """Parse allowed CORS origins from the environment or fall back to local React dev URLs."""
    raw_origins = os.getenv("CORS_ORIGINS", "")
    parsed = [origin.strip() for origin in raw_origins.split(",") if origin.strip()]
    return parsed or DEFAULT_CORS_ORIGINS


app = FastAPI(
    title=APP_TITLE,
    description=(
        "Backend API for WANDER-AI Feature 1 ('What Can I Do Right Now?'). "
        "Provides real-time context-aware activity recommendations across "
        "Adventure Finder, Themed Experience Finder, and Activity Finder."
    ),
    version=APP_VERSION,
)

# Enable CORS so the separate React frontend (e.g., Vite on :5173 or CRA on :3000)
# can send requests to this FastAPI backend from the browser.
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(activities_router)
app.include_router(auth_router)
app.include_router(recommendations_router)
app.include_router(venue_recommendations_router)
app.include_router(belagavi_preview_router)
app.include_router(crowd_predictor_router)
app.include_router(live_crowd_router)


@app.get("/", tags=["General"])
def read_root() -> dict[str, str]:
    """Welcome endpoint confirming the WANDER-AI backend is reachable."""
    return {
        "message": "Welcome to WANDER-AI Feature 1 Backend ('What Can I Do Right Now?')",
        "version": APP_VERSION,
        "docs_url": "/docs",
        "health_url": "/health",
    }


@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    """Health-check endpoint used to verify the API server is running properly."""
    return {
        "status": "ok",
        "service": "wander-ai-feature-1-backend",
        "environment": ENVIRONMENT,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
