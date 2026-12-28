"""
Recommendation route for WANDER-AI Feature 1
("What Can I Do Right Now?" – Real-Time Context Engine).
"""

from fastapi import APIRouter, HTTPException

from models.schemas import RecommendationRequest, RecommendationResponse
from services.recommendation_service import RecommendationService

router = APIRouter(prefix="/recommendations", tags=["Recommendations"])


@router.post(
    "",
    response_model=RecommendationResponse,
    summary="Get context-aware activity recommendations",
    description=(
        "Filters and ranks activities using rule-based context checks (budget, "
        "available time, group size, categories, interests, and available weather/distance info). "
        "Explicitly reports sample data and unverified travel/weather status."
    ),
)
def get_recommendations(request: RecommendationRequest) -> RecommendationResponse:
    """Evaluate user context and return ranked suitable activities."""
    try:
        service = RecommendationService()
        return service.recommend(request)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Unable to generate recommendations: {exc}",
        ) from exc
