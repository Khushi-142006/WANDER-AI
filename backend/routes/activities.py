"""
Activity retrieval routes for WANDER-AI Feature 1.

Exposes GET /activities to inspect the activity dataset with optional
category and interest-tag filtering.
"""

from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from data.loader import load_sample_activities
from models.schemas import ActivityCategory, ActivityListResponse

router = APIRouter(prefix="/activities", tags=["Activities"])


@router.get(
    "",
    response_model=ActivityListResponse,
    summary="Retrieve available activities",
    description=(
        "Returns activities from the dataset. Optionally filter by category "
        "and/or interest tag. Currently backed by clearly labeled sample/demo data."
    ),
)
def get_activities(
    category: Optional[ActivityCategory] = Query(
        default=None,
        description=(
            "Filter by category: 'Adventure Finder', 'Themed Experience Finder', "
            "or 'Activity Finder'."
        ),
    ),
    interest: Optional[str] = Query(
        default=None,
        min_length=1,
        description="Filter by a single interest tag (case-insensitive, e.g. 'nature').",
    ),
) -> ActivityListResponse:
    """Return activities optionally filtered by category and/or interest tag."""
    normalized_interest: Optional[str] = None
    if interest is not None:
        normalized_interest = interest.strip().lower()
        if not normalized_interest:
            raise HTTPException(
                status_code=422,
                detail="Query parameter 'interest' cannot be blank or whitespace only.",
            )

    try:
        activities = load_sample_activities()
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Unable to load activity dataset: {exc}",
        ) from exc

    if category is not None:
        activities = [item for item in activities if item.category == category]

    if normalized_interest is not None:
        activities = [
            item for item in activities if normalized_interest in item.interest_tags
        ]

    return ActivityListResponse(
        total=len(activities),
        contains_sample_data=any(item.is_sample_data for item in activities),
        activities=activities,
    )
