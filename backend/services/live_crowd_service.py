"""
Opt-in website device-based live crowd estimation service for WANDER-AI.

Privacy & reliability invariants:
- No location is accepted or stored without explicit user opt-in submission.
- Temporary random session IDs only (no names, emails, accounts, or PII).
- Only the single most recent active observation per session is kept (no movement history).
- Observations older than `window_seconds` (default 300s / 5 minutes) are purged.
- Geospatial checks use Shapely for verified GeoJSON polygons or explicitly labeled
  approximate radius geofences derived from verified venue coordinates.
- Overlapping destination geofences deterministically assign at most ONE destination
  per participant observation (verified polygon > smaller area > closest centroid).
- Participatory device counts are strictly labeled as consenting WANDER-AI participant counts,
  never total visitor counts or combined silently with historical/ML predictions.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from math import atan2, cos, radians, sin, sqrt
import os
import threading
from typing import Any, Literal, Optional, Protocol
from zoneinfo import ZoneInfo

from shapely.geometry import Point, shape
from shapely.geometry.base import BaseGeometry

from data import DEFAULT_BELAGAVI_DATASET_PATH, load_real_world_venues_and_offerings
from models.schemas import Venue

IST = ZoneInfo("Asia/Kolkata")

BoundaryType = Literal["verified_polygon", "approximate_radius", "coordinates_unverified"]
CrowdDensityLabel = Literal[
    "Low participating-device density",
    "Moderate participating-device density",
    "High participating-device density",
    "Insufficient location coverage",
]

# Approximate radius defaults (meters) when a destination lacks a verified GeoJSON polygon.
DEFAULT_APPROX_RADIUS_BY_TYPE_M: dict[str, float] = {
    "cafe": 120.0,
    "restaurant": 120.0,
    "multi_experience_venue": 150.0,
    "temple": 200.0,
    "heritage_site": 250.0,
    "waterfall": 350.0,
    "lakefront": 400.0,
    "viewpoint": 450.0,
}
DEFAULT_FALLBACK_RADIUS_M = 300.0
VENUE_SPECIFIC_RADIUS_OVERRIDE_M: dict[str, float] = {
    "VEN-BGM-BHIMGAD-WLS": 1200.0,
    "VEN-BGM-NAVILUTIRTHA-DAM": 500.0,
    "VEN-BGM-RAKKASKOP": 500.0,
}


def _haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6_371_000.0
    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
    return 2.0 * r * atan2(sqrt(a), sqrt(1.0 - a))


def _meters_to_deg_lat(meters: float) -> float:
    return meters / 111_320.0


def _meters_to_deg_lon(meters: float, lat: float) -> float:
    denom = max(0.1, cos(radians(lat))) * 111_320.0
    return meters / denom


@dataclass(frozen=True)
class DestinationGeofence:
    """Geospatial representation of a destination for Shapely containment checks."""

    venue_id: str
    venue_name: str
    place_type: str
    boundary_type: BoundaryType
    geometry: Optional[BaseGeometry]
    centroid_lat: Optional[float]
    centroid_lon: Optional[float]
    approx_radius_meters: Optional[float]
    geographical_area: Optional[str]
    min_devices_for_coverage: int
    moderate_threshold: int
    high_threshold: int


@dataclass
class ActiveSessionObservation:
    """Latest single opt-in observation stored for an active participant session."""

    session_id: str
    assigned_venue_id: Optional[str]
    boundary_type: Optional[BoundaryType]
    accuracy_meters: float
    updated_at: datetime
    last_submitted_at: datetime
    assignment_status: Literal[
        "assigned",
        "outside_all_geofences",
        "rejected_low_accuracy",
        "ambiguous_overlap_resolved",
    ]


class LiveCrowdStore(Protocol):
    """Storage abstraction supporting in-memory prototype storage or future Redis backend."""

    def get_observation(self, session_id: str) -> Optional[ActiveSessionObservation]: ...

    def upsert_observation(self, obs: ActiveSessionObservation) -> None: ...

    def delete_observation(self, session_id: str) -> bool: ...

    def prune_and_list_active(self, cutoff_utc: datetime) -> list[ActiveSessionObservation]: ...

    def clear(self) -> None: ...


class InMemoryLiveCrowdStore:
    """Thread-safe ephemeral in-memory store storing at most one active record per session."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._sessions: dict[str, ActiveSessionObservation] = {}

    def get_observation(self, session_id: str) -> Optional[ActiveSessionObservation]:
        with self._lock:
            return self._sessions.get(session_id)

    def upsert_observation(self, obs: ActiveSessionObservation) -> None:
        with self._lock:
            self._sessions[obs.session_id] = obs

    def delete_observation(self, session_id: str) -> bool:
        with self._lock:
            return self._sessions.pop(session_id, None) is not None

    def prune_and_list_active(self, cutoff_utc: datetime) -> list[ActiveSessionObservation]:
        with self._lock:
            expired = [
                sid
                for sid, obs in self._sessions.items()
                if obs.updated_at < cutoff_utc
            ]
            for sid in expired:
                del self._sessions[sid]
            return list(self._sessions.values())

    def clear(self) -> None:
        with self._lock:
            self._sessions.clear()


class LiveCrowdConfig:
    """Configurable thresholds for opt-in live crowd aggregation."""

    def __init__(
        self,
        window_seconds: Optional[int] = None,
        max_allowed_accuracy_meters: Optional[float] = None,
        small_geofence_accuracy_multiplier: Optional[float] = None,
        min_update_interval_seconds: Optional[float] = None,
        min_devices_for_coverage: Optional[int] = None,
        moderate_threshold: Optional[int] = None,
        high_threshold: Optional[int] = None,
    ) -> None:
        self.window_seconds = (
            window_seconds
            if window_seconds is not None
            else int(os.getenv("LIVE_CROWD_WINDOW_SECONDS", "300"))
        )
        self.max_allowed_accuracy_meters = (
            max_allowed_accuracy_meters
            if max_allowed_accuracy_meters is not None
            else float(os.getenv("LIVE_CROWD_MAX_ACCURACY_METERS", "250"))
        )
        self.small_geofence_accuracy_multiplier = (
            small_geofence_accuracy_multiplier
            if small_geofence_accuracy_multiplier is not None
            else float(os.getenv("LIVE_CROWD_ACCURACY_RADIUS_MULTIPLIER", "1.2"))
        )
        self.min_update_interval_seconds = (
            min_update_interval_seconds
            if min_update_interval_seconds is not None
            else float(os.getenv("LIVE_CROWD_MIN_UPDATE_INTERVAL_SECONDS", "3.0"))
        )
        self.min_devices_for_coverage = (
            min_devices_for_coverage
            if min_devices_for_coverage is not None
            else int(os.getenv("LIVE_CROWD_MIN_DEVICES_COVERAGE", "3"))
        )
        self.moderate_threshold = (
            moderate_threshold
            if moderate_threshold is not None
            else int(os.getenv("LIVE_CROWD_MODERATE_THRESHOLD", "6"))
        )
        self.high_threshold = (
            high_threshold
            if high_threshold is not None
            else int(os.getenv("LIVE_CROWD_HIGH_THRESHOLD", "12"))
        )


def _build_approximate_polygon(lat: float, lon: float, radius_meters: float) -> BaseGeometry:
    """Create a Shapely geodesic-scaled elliptical approximation polygon around (lat, lon)."""
    # Approximate circle in lon/lat degrees calibrated at `lat`, then inspect with Shapely.
    from shapely.geometry import Polygon

    steps = 36
    dlat = _meters_to_deg_lat(radius_meters)
    dlon = _meters_to_deg_lon(radius_meters, lat)
    ring: list[tuple[float, float]] = []
    for idx in range(steps):
        angle = 2.0 * 3.141592653589793 * idx / steps
        ring.append((lon + dlon * cos(angle), lat + dlat * sin(angle)))
    ring.append(ring[0])
    return Polygon(ring)


def build_geofences_from_venues(
    venues: list[Venue],
    default_min_coverage: int = 3,
    default_moderate: int = 6,
    default_high: int = 12,
) -> dict[str, DestinationGeofence]:
    """Construct Shapely geofences from real-world venues without inventing precise polygons."""
    out: dict[str, DestinationGeofence] = {}
    for v in venues:
        geojson = getattr(v, "geofence_geojson", None)
        if geojson and isinstance(geojson, dict):
            geom = shape(geojson)
            c_pt = geom.centroid
            out[v.id] = DestinationGeofence(
                venue_id=v.id,
                venue_name=v.name,
                place_type=v.place_type,
                boundary_type="verified_polygon",
                geometry=geom,
                centroid_lat=c_pt.y,
                centroid_lon=c_pt.x,
                approx_radius_meters=None,
                geographical_area=v.geographical_area,
                min_devices_for_coverage=default_min_coverage,
                moderate_threshold=default_moderate,
                high_threshold=default_high,
            )
            continue

        if v.coordinates is not None and v.coordinates.is_verified:
            lat = v.coordinates.latitude
            lon = v.coordinates.longitude
            rad_m = VENUE_SPECIFIC_RADIUS_OVERRIDE_M.get(
                v.id,
                DEFAULT_APPROX_RADIUS_BY_TYPE_M.get(
                    v.place_type, DEFAULT_FALLBACK_RADIUS_M
                ),
            )
            geom = _build_approximate_polygon(lat, lon, rad_m)
            out[v.id] = DestinationGeofence(
                venue_id=v.id,
                venue_name=v.name,
                place_type=v.place_type,
                boundary_type="approximate_radius",
                geometry=geom,
                centroid_lat=lat,
                centroid_lon=lon,
                approx_radius_meters=rad_m,
                geographical_area=v.geographical_area,
                min_devices_for_coverage=default_min_coverage,
                moderate_threshold=default_moderate,
                high_threshold=default_high,
            )
            continue

        out[v.id] = DestinationGeofence(
            venue_id=v.id,
            venue_name=v.name,
            place_type=v.place_type,
            boundary_type="coordinates_unverified",
            geometry=None,
            centroid_lat=None,
            centroid_lon=None,
            approx_radius_meters=None,
            geographical_area=v.geographical_area,
            min_devices_for_coverage=default_min_coverage,
            moderate_threshold=default_moderate,
            high_threshold=default_high,
        )
    return out


class LiveCrowdService:
    """Consent-based ephemeral device crowd estimator built on Shapely geofencing."""

    def __init__(
        self,
        store: Optional[LiveCrowdStore] = None,
        config: Optional[LiveCrowdConfig] = None,
        geofences: Optional[dict[str, DestinationGeofence]] = None,
        now_provider: Optional[Any] = None,
    ) -> None:
        self.store: LiveCrowdStore = store or InMemoryLiveCrowdStore()
        self.config: LiveCrowdConfig = config or LiveCrowdConfig()
        self._now_provider = now_provider or (lambda: datetime.now(timezone.utc))
        if geofences is not None:
            self.geofences = geofences
        else:
            dataset = load_real_world_venues_and_offerings(DEFAULT_BELAGAVI_DATASET_PATH)
            self.geofences = build_geofences_from_venues(
                dataset.venues,
                default_min_coverage=self.config.min_devices_for_coverage,
                default_moderate=self.config.moderate_threshold,
                default_high=self.config.high_threshold,
            )

    def _utc_now(self) -> datetime:
        dt = self._now_provider()
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)

    def _cutoff(self, now_utc: datetime) -> datetime:
        return now_utc - timedelta(seconds=self.config.window_seconds)

    def submit_observation(
        self,
        session_id: str,
        latitude: float,
        longitude: float,
        accuracy_meters: float,
        client_timestamp: Optional[datetime] = None,
    ) -> dict[str, Any]:
        """Validate accuracy, enforce rate limits, run Shapely containment, and store at most one record."""
        now_utc = self._utc_now()
        cutoff = self._cutoff(now_utc)

        # Reject future timestamps > 120s or already-stale client timestamps
        effective_ts = now_utc
        if client_timestamp is not None:
            c_utc = (
                client_timestamp.replace(tzinfo=timezone.utc)
                if client_timestamp.tzinfo is None
                else client_timestamp.astimezone(timezone.utc)
            )
            if c_utc > now_utc + timedelta(seconds=120):
                raise ValueError("Client timestamp cannot be significantly in the future.")
            if c_utc < cutoff:
                return {
                    "accepted": False,
                    "status": "stale_timestamp_ignored",
                    "assigned_venue_id": None,
                    "assigned_venue_name": None,
                    "boundary_type": None,
                    "overlap_note": None,
                    "message": (
                        f"Observation timestamp is older than the active {self.config.window_seconds}s window."
                    ),
                }
            effective_ts = c_utc

        # Check rate limit per participant session
        prev = self.store.get_observation(session_id)
        if prev is not None:
            elapsed = (now_utc - prev.last_submitted_at).total_seconds()
            if elapsed < self.config.min_update_interval_seconds:
                return {
                    "accepted": False,
                    "status": "rate_limited",
                    "assigned_venue_id": prev.assigned_venue_id,
                    "assigned_venue_name": (
                        self.geofences[prev.assigned_venue_id].venue_name
                        if prev.assigned_venue_id and prev.assigned_venue_id in self.geofences
                        else None
                    ),
                    "boundary_type": prev.boundary_type,
                    "overlap_note": None,
                    "message": (
                        f"Update frequency limited (minimum {self.config.min_update_interval_seconds:.0f}s between reports)."
                    ),
                }

        # Global accuracy threshold check
        if accuracy_meters > self.config.max_allowed_accuracy_meters:
            self.store.upsert_observation(
                ActiveSessionObservation(
                    session_id=session_id,
                    assigned_venue_id=None,
                    boundary_type=None,
                    accuracy_meters=accuracy_meters,
                    updated_at=effective_ts,
                    last_submitted_at=now_utc,
                    assignment_status="rejected_low_accuracy",
                )
            )
            return {
                "accepted": False,
                "status": "rejected_low_accuracy",
                "assigned_venue_id": None,
                "assigned_venue_name": None,
                "boundary_type": None,
                "overlap_note": None,
                "message": (
                    f"GPS accuracy (±{round(accuracy_meters)}m) exceeds the maximum allowed threshold "
                    f"(±{round(self.config.max_allowed_accuracy_meters)}m); not assigned to any destination."
                ),
            }

        device_pt = Point(longitude, latitude)
        matching: list[tuple[DestinationGeofence, float]] = []
        accuracy_rejected_geofences: list[DestinationGeofence] = []

        for gf in self.geofences.values():
            if gf.geometry is None or gf.centroid_lat is None or gf.centroid_lon is None:
                continue
            if gf.geometry.covers(device_pt):
                # Enforce per-geofence accuracy suitability so coarse GPS cannot claim small venues
                if (
                    gf.approx_radius_meters is not None
                    and accuracy_meters
                    > gf.approx_radius_meters * self.config.small_geofence_accuracy_multiplier
                ):
                    accuracy_rejected_geofences.append(gf)
                    continue
                dist_m = _haversine_meters(latitude, longitude, gf.centroid_lat, gf.centroid_lon)
                matching.append((gf, dist_m))

        if not matching and accuracy_rejected_geofences:
            self.store.upsert_observation(
                ActiveSessionObservation(
                    session_id=session_id,
                    assigned_venue_id=None,
                    boundary_type=None,
                    accuracy_meters=accuracy_meters,
                    updated_at=effective_ts,
                    last_submitted_at=now_utc,
                    assignment_status="rejected_low_accuracy",
                )
            )
            return {
                "accepted": False,
                "status": "insufficient_accuracy_for_small_geofence",
                "assigned_venue_id": None,
                "assigned_venue_name": None,
                "boundary_type": None,
                "overlap_note": None,
                "message": (
                    f"GPS accuracy (±{round(accuracy_meters)}m) is too coarse for the matching small geofence."
                ),
            }

        if not matching:
            self.store.upsert_observation(
                ActiveSessionObservation(
                    session_id=session_id,
                    assigned_venue_id=None,
                    boundary_type=None,
                    accuracy_meters=accuracy_meters,
                    updated_at=effective_ts,
                    last_submitted_at=now_utc,
                    assignment_status="outside_all_geofences",
                )
            )
            return {
                "accepted": True,
                "status": "outside_geofences",
                "assigned_venue_id": None,
                "assigned_venue_name": None,
                "boundary_type": None,
                "overlap_note": None,
                "message": "Device location is outside all tracked destination geofences (still kept private and ephemereal).",
            }

        # Deterministic overlap tie-breaking:
        # 1) verified_polygon (0) beats approximate_radius (1)
        # 2) smaller polygon area / approx radius (inner landmark beats surrounding complex)
        # 3) closest centroid distance
        # 4) lexicographical venue_id
        matching.sort(
            key=lambda pair: (
                0 if pair[0].boundary_type == "verified_polygon" else 1,
                pair[0].geometry.area if pair[0].geometry is not None else 999999.0,
                pair[1],
                pair[0].venue_id,
            )
        )
        chosen_gf, _ = matching[0]
        overlap_note: Optional[str] = None
        assignment_status: Literal[
            "assigned", "ambiguous_overlap_resolved"
        ] = "assigned"
        if len(matching) > 1:
            overlap_note = (
                f"Resolved overlapping geofences ({len(matching)} candidates) deterministically "
                f"to most specific destination: {chosen_gf.venue_name}."
            )
            assignment_status = "ambiguous_overlap_resolved"

        self.store.upsert_observation(
            ActiveSessionObservation(
                session_id=session_id,
                assigned_venue_id=chosen_gf.venue_id,
                boundary_type=chosen_gf.boundary_type,
                accuracy_meters=accuracy_meters,
                updated_at=effective_ts,
                last_submitted_at=now_utc,
                assignment_status=assignment_status,
            )
        )

        return {
            "accepted": True,
            "status": "assigned",
            "assigned_venue_id": chosen_gf.venue_id,
            "assigned_venue_name": chosen_gf.venue_name,
            "boundary_type": chosen_gf.boundary_type,
            "overlap_note": overlap_note,
            "message": f"Updated active opt-in observation for {chosen_gf.venue_name}.",
        }

    def end_session(self, session_id: str) -> dict[str, Any]:
        removed = self.store.delete_observation(session_id)
        return {
            "ended": True,
            "session_removed": removed,
            "message": "Participant session ended and location observation purged.",
        }

    def _classify_density(
        self, count: int, gf: DestinationGeofence
    ) -> CrowdDensityLabel:
        if count < gf.min_devices_for_coverage:
            return "Insufficient location coverage"
        if count >= gf.high_threshold:
            return "High participating-device density"
        if count >= gf.moderate_threshold:
            return "Moderate participating-device density"
        return "Low participating-device density"

    def get_aggregates(
        self,
        venue_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Compute active privacy-preserving aggregates across all or one destination."""
        now_utc = self._utc_now()
        cutoff = self._cutoff(now_utc)
        active_obs = self.store.prune_and_list_active(cutoff)

        by_venue: dict[str, list[ActiveSessionObservation]] = {}
        for obs in active_obs:
            if obs.assigned_venue_id:
                by_venue.setdefault(obs.assigned_venue_id, []).append(obs)

        target_ids = [venue_id] if venue_id is not None else list(self.geofences.keys())
        items: list[dict[str, Any]] = []
        for vid in target_ids:
            gf = self.geofences.get(vid)
            if gf is None:
                continue
            obs_list = by_venue.get(vid, [])
            count = len(obs_list)
            latest_dt = max((o.updated_at for o in obs_list), default=None)
            density = self._classify_density(count, gf)
            items.append(
                {
                    "venue_id": gf.venue_id,
                    "venue_name": gf.venue_name,
                    "place_type": gf.place_type,
                    "geographical_area": gf.geographical_area,
                    "active_participating_devices": count,
                    "crowd_density_classification": density,
                    "sufficient_coverage": count >= gf.min_devices_for_coverage,
                    "minimum_devices_required_for_classification": gf.min_devices_for_coverage,
                    "geofence_boundary_type": gf.boundary_type,
                    "approximate_radius_meters": gf.approx_radius_meters,
                    "last_updated_at_ist": (
                        latest_dt.astimezone(IST).isoformat() if latest_dt else None
                    ),
                    "window_seconds": self.config.window_seconds,
                    "data_source": "opt_in_device_observations",
                    "coverage_note": (
                        "Participating WANDER-AI opt-in devices only (does not equal total visitors)."
                        if count > 0
                        else "No active consenting WANDER-AI participants currently inside this geofence."
                    ),
                }
            )

        return {
            "generated_at_ist": now_utc.astimezone(IST).isoformat(),
            "window_seconds": self.config.window_seconds,
            "total_active_participating_sessions": len(active_obs),
            "destinations_with_active_devices": sum(
                1 for item in items if item["active_participating_devices"] > 0
            ),
            "privacy_notice": (
                "Counts represent consenting WANDER-AI participant sessions within the active "
                f"{self.config.window_seconds}-second window. Individual coordinates and session IDs are never returned."
            ),
            "data_source": "opt_in_device_observations",
            "destinations": items,
        }


_DEFAULT_LIVE_CROWD_SERVICE: Optional[LiveCrowdService] = None


def get_live_crowd_service() -> LiveCrowdService:
    global _DEFAULT_LIVE_CROWD_SERVICE
    if _DEFAULT_LIVE_CROWD_SERVICE is None:
        _DEFAULT_LIVE_CROWD_SERVICE = LiveCrowdService()
    return _DEFAULT_LIVE_CROWD_SERVICE
