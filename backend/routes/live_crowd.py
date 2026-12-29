"""
Opt-in website device-based live crowd estimation endpoints.

Exposes:
- POST /crowd/live/contribute
- POST /crowd/live/end-session
- GET  /crowd/live/aggregates
- GET  /crowd/live/aggregates/{venue_id}
"""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from services.live_crowd_service import get_live_crowd_service

router = APIRouter(prefix="/crowd/live", tags=["Opt-In Live Crowd Estimation"])


class LiveCrowdContributeRequest(BaseModel):
    session_id: str = Field(..., min_length=8, max_length=128)
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    accuracy_meters: float = Field(..., gt=0.0, le=50000.0)
    timestamp: Optional[datetime] = None


class LiveCrowdEndSessionRequest(BaseModel):
    session_id: str = Field(..., min_length=8, max_length=128)


@router.post("/contribute")
def contribute_live_location(payload: LiveCrowdContributeRequest) -> dict:
    """Receive an explicit opt-in location ping for ephemeral geofence crowd aggregation."""
    svc = get_live_crowd_service()
    try:
        return svc.submit_observation(
            session_id=payload.session_id.strip(),
            latitude=payload.latitude,
            longitude=payload.longitude,
            accuracy_meters=payload.accuracy_meters,
            client_timestamp=payload.timestamp,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/end-session")
def end_live_crowd_session(payload: LiveCrowdEndSessionRequest) -> dict:
    """Immediately stop counting an opt-in participant session and purge its stored coordinate assignment."""
    svc = get_live_crowd_service()
    return svc.end_session(session_id=payload.session_id.strip())


@router.get("/aggregates")
def list_live_crowd_aggregates() -> dict:
    """Return privacy-preserving participating-device density aggregates across real-world destinations."""
    svc = get_live_crowd_service()
    return svc.get_aggregates()


@router.get("/aggregates/{venue_id}")
def get_live_crowd_aggregate_for_venue(venue_id: str) -> dict:
    """Return live participating-device density aggregate for a single destination ID."""
    svc = get_live_crowd_service()
    result = svc.get_aggregates(venue_id=venue_id)
    if not result["destinations"]:
        raise HTTPException(status_code=404, detail=f"Unknown destination ID: {venue_id}")
    return {
        **result,
        "destination": result["destinations"][0],
    }
