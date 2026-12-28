"""API route modules for WANDER-AI Feature 1."""

from routes.activities import router as activities_router
from routes.belagavi_preview import router as belagavi_preview_router
from routes.recommendations import router as recommendations_router
from routes.venue_recommendations import router as venue_recommendations_router

__all__ = [
    "activities_router",
    "belagavi_preview_router",
    "recommendations_router",
    "venue_recommendations_router",
]
