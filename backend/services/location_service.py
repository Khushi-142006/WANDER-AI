"""
Location and distance service module for WANDER-AI Feature 1.

Strictly separates straight-line (Haversine) distance between verified
coordinates from road/travel distance and travel time, which require a
configured Maps/routing provider.
"""

import atexit
from collections import OrderedDict
import hashlib
import math
import os
import re
import threading
import time
from typing import Any, Callable, Literal, Optional, Protocol

import httpx
from pydantic import BaseModel, Field

from models.schemas import Coordinates
from services.config import ExternalServicesConfig, load_external_services_config

EARTH_RADIUS_KM = 6371.0
ORS_DIRECTIONS_BASE_URL = "https://api.heigit.org/openrouteservice/v2/directions"
DEFAULT_ORS_TRAVEL_MODE = "driving-car"
ORS_NO_ROUTE_ERROR_CODES = {2009, 2010}
NOMINATIM_SEARCH_URL = "https://nominatim.openstreetmap.org/search"
PHOTON_SEARCH_URL = "https://photon.komoot.io/api/"
BELAGAVI_GEOCODING_BOUNDS: tuple[float, float, float, float] = (15.25, 16.65, 73.85, 75.55)
_GENERIC_DISTRICT_LOCATION_TERMS = {
    "belagavi",
    "belgaum",
    "belagavi district",
    "belgaum district",
    "belagavi karnataka",
    "belgaum karnataka",
}

DEFAULT_HTTP_LIMITS = httpx.Limits(
    max_connections=16,
    max_keepalive_connections=8,
    keepalive_expiry=30.0,
)
DEFAULT_ROUTE_CACHE_TTL_SECONDS = 600.0
DEFAULT_ROUTE_CACHE_MAX_ENTRIES = 512
_HTTP_POOL_LOCK = threading.Lock()
_SHARED_ORS_CLIENT: Optional[httpx.Client] = None
_SHARED_GEOCODING_CLIENT: Optional[httpx.Client] = None


RouteCacheKey = tuple[str, str, str, str, float, float, float, float]


class RouteTTLCache:
    """Thread-safe bounded LRU + TTL cache for successful verified ORS route estimates."""

    def __init__(
        self,
        max_entries: int = DEFAULT_ROUTE_CACHE_MAX_ENTRIES,
        ttl_seconds: float = DEFAULT_ROUTE_CACHE_TTL_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if max_entries <= 0:
            raise ValueError("max_entries must be > 0.")
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be > 0.")
        self.max_entries = max_entries
        self.ttl_seconds = ttl_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._entries: OrderedDict[RouteCacheKey, tuple[float, "DistanceResult"]] = OrderedDict()

    def get(self, key: RouteCacheKey) -> Optional["DistanceResult"]:
        """Return a fresh cached DistanceResult copy, or None if missing/expired."""
        now = self._clock()
        with self._lock:
            item = self._entries.get(key)
            if item is None:
                return None
            expires_at, result = item
            if now >= expires_at:
                del self._entries[key]
                return None
            self._entries.move_to_end(key)
            return result.model_copy()

    def set(self, key: RouteCacheKey, value: "DistanceResult") -> None:
        """Store only successful live road_routing DistanceResult values."""
        if (
            not value.available
            or value.distance_type != "road_routing"
            or not value.is_live_maps_data
            or value.road_distance_km is None
            or value.estimated_travel_time_minutes is None
        ):
            return
        expires_at = self._clock() + self.ttl_seconds
        with self._lock:
            if key in self._entries:
                self._entries.move_to_end(key)
            self._entries[key] = (expires_at, value.model_copy())
            while len(self._entries) > self.max_entries:
                self._entries.popitem(last=False)

    def clear(self) -> None:
        """Remove all cached route entries."""
        with self._lock:
            self._entries.clear()

    def keys_snapshot(self) -> list[RouteCacheKey]:
        """Return current cache keys (primarily for test inspection)."""
        with self._lock:
            return list(self._entries.keys())

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)


_DEFAULT_ROUTE_CACHE = RouteTTLCache()


def clear_route_cache() -> None:
    """Clear the shared in-memory ORS route TTL cache."""
    _DEFAULT_ROUTE_CACHE.clear()


def _get_shared_ors_client() -> httpx.Client:
    """Return a thread-safe reusable keep-alive httpx.Client for ORS Directions calls."""
    global _SHARED_ORS_CLIENT
    with _HTTP_POOL_LOCK:
        if _SHARED_ORS_CLIENT is None or _SHARED_ORS_CLIENT.is_closed:
            _SHARED_ORS_CLIENT = httpx.Client(
                limits=DEFAULT_HTTP_LIMITS,
                timeout=httpx.Timeout(connect=5.0, read=10.0, write=5.0, pool=5.0),
            )
        return _SHARED_ORS_CLIENT


def _get_shared_geocoding_client() -> httpx.Client:
    """Return a thread-safe reusable keep-alive httpx.Client for geocoding lookups."""
    global _SHARED_GEOCODING_CLIENT
    with _HTTP_POOL_LOCK:
        if _SHARED_GEOCODING_CLIENT is None or _SHARED_GEOCODING_CLIENT.is_closed:
            _SHARED_GEOCODING_CLIENT = httpx.Client(
                limits=DEFAULT_HTTP_LIMITS,
                timeout=httpx.Timeout(connect=5.0, read=6.0, write=5.0, pool=5.0),
            )
        return _SHARED_GEOCODING_CLIENT


def close_shared_http_clients() -> None:
    """Safely close reusable HTTP connection pools at shutdown or during test cleanup."""
    global _SHARED_ORS_CLIENT, _SHARED_GEOCODING_CLIENT
    with _HTTP_POOL_LOCK:
        for client in (_SHARED_ORS_CLIENT, _SHARED_GEOCODING_CLIENT):
            if client is not None and not client.is_closed:
                client.close()
        _SHARED_ORS_CLIENT = None
        _SHARED_GEOCODING_CLIENT = None


atexit.register(close_shared_http_clients)


class GeocodingResult(BaseModel):
    """Structured result for resolving a user-supplied starting location text."""

    resolved: bool = False
    coordinates: Optional[Coordinates] = None
    provider: Optional[str] = None
    resolved_label: Optional[str] = None
    source_name: Optional[str] = None
    source_url: Optional[str] = None
    message: str


class GeocodingProvider(Protocol):
    """Interface for backend locality geocoding providers."""

    provider_name: str

    def geocode(
        self,
        query: str,
        scope_bounds: Optional[tuple[float, float, float, float]] = None,
    ) -> GeocodingResult:
        """Resolve a locality query to validated Coordinates without inventing defaults."""
        ...


class DistanceResult(BaseModel):
    """Structured distance/travel response distinguishing straight-line vs. routing data."""

    available: bool = Field(
        default=False,
        description="True when a valid distance measurement could be computed.",
    )
    distance_type: Literal["straight_line_haversine", "road_routing", "unavailable"] = Field(
        default="unavailable",
        description="Clarifies whether distance is mathematical straight-line or road routing.",
    )
    straight_line_distance_km: Optional[float] = Field(
        default=None,
        ge=0.0,
        description="Great-circle distance in km (only from verified coordinates).",
    )
    road_distance_km: Optional[float] = Field(
        default=None,
        ge=0.0,
        description="Actual road/travel distance in km (requires a live Maps provider).",
    )
    estimated_travel_time_minutes: Optional[int] = Field(
        default=None,
        ge=0,
        description="Estimated travel duration in minutes (requires a live Maps provider).",
    )
    is_live_maps_data: bool = Field(
        default=False,
        description="True only when road distance/travel time came from a live Maps API.",
    )
    provider: Optional[str] = Field(
        default=None,
        description="Configured Maps/routing provider name, if any.",
    )
    travel_mode: Optional[str] = Field(
        default=None,
        description="Routing travel profile used (e.g., 'driving-car'), if any.",
    )
    route_geometry: Optional[list[list[float]]] = Field(
        default=None,
        description="Ordered [latitude, longitude] road polyline coordinates returned by routing provider.",
    )
    message: str = Field(
        ...,
        description="Clear explanation of how distance was computed or why it is unavailable.",
    )


class MapsRoutingProvider(Protocol):
    """Interface that any future live Maps/routing API client should implement."""

    provider_name: str

    def fetch_route_metrics(
        self,
        origin: Coordinates,
        destination: Coordinates,
        api_key: str,
    ) -> DistanceResult:
        """Fetch live road distance and travel time between two verified coordinates."""
        ...


def haversine_km(origin: Coordinates, destination: Coordinates) -> float:
    """Compute great-circle straight-line distance in kilometers between two coordinates."""
    lat1 = math.radians(origin.latitude)
    lon1 = math.radians(origin.longitude)
    lat2 = math.radians(destination.latitude)
    lon2 = math.radians(destination.longitude)

    delta_lat = lat2 - lat1
    delta_lon = lon2 - lon1

    a = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(delta_lon / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return round(EARTH_RADIUS_KM * c, 2)


class OpenRouteServiceProvider:
    """
    Live routing adapter for the OpenRouteService Directions API v2.

    Reads the backend API key only via caller arguments (never hardcoded or sent to clients),
    validates verified coordinates before calling the API, enforces explicit connect/read
    timeouts, and fails safely to DistanceResult(available=False) on all errors.
    """

    provider_name = "openrouteservice"

    def __init__(
        self,
        travel_mode: str = DEFAULT_ORS_TRAVEL_MODE,
        connect_timeout: float = 5.0,
        read_timeout: float = 10.0,
        base_url: str = ORS_DIRECTIONS_BASE_URL,
        http_client: Optional[httpx.Client] = None,
        use_cache: Optional[bool] = None,
        route_cache: Optional[RouteTTLCache] = None,
    ) -> None:
        self.travel_mode = travel_mode
        self.connect_timeout = connect_timeout
        self.read_timeout = read_timeout
        self.base_url = base_url.rstrip("/")
        self._http_client = http_client
        if use_cache is None:
            self.use_cache = True if (route_cache is not None or http_client is None) else False
        else:
            self.use_cache = use_cache
        self._route_cache = route_cache if route_cache is not None else _DEFAULT_ROUTE_CACHE

    def _build_cache_key(
        self,
        origin: Coordinates,
        destination: Coordinates,
        api_key: str,
    ) -> RouteCacheKey:
        """Build a normalized, secret-safe cache key isolating endpoints, mode, and key identity."""
        key_digest = hashlib.sha256(api_key.strip().encode("utf-8")).hexdigest()[:16]
        return (
            self.provider_name,
            self.base_url,
            self.travel_mode,
            key_digest,
            round(origin.latitude, 6),
            round(origin.longitude, 6),
            round(destination.latitude, 6),
            round(destination.longitude, 6),
        )

    def _unavailable(self, message: str) -> DistanceResult:
        """Build an explicit unavailable DistanceResult without fabricating metrics."""
        return DistanceResult(
            available=False,
            distance_type="unavailable",
            straight_line_distance_km=None,
            road_distance_km=None,
            estimated_travel_time_minutes=None,
            is_live_maps_data=False,
            provider=self.provider_name,
            travel_mode=self.travel_mode,
            message=message,
        )

    @staticmethod
    def _extract_ors_error_code(payload: Any) -> tuple[Optional[int], Optional[str]]:
        """Extract numeric error code and message from an ORS error JSON payload if present."""
        if not isinstance(payload, dict):
            return None, None
        error_obj = payload.get("error")
        if isinstance(error_obj, dict):
            raw_code = error_obj.get("code")
            raw_msg = error_obj.get("message")
            return (
                int(raw_code) if isinstance(raw_code, int) else None,
                str(raw_msg) if raw_msg is not None else None,
            )
        return None, None

    @staticmethod
    def _decode_polyline5(encoded: str) -> list[list[float]]:
        """Decode an ORS/Google encoded polyline (precision 1e5) into [lat, lon] pairs."""
        coords: list[list[float]] = []
        index = 0
        lat = 0
        lng = 0
        length = len(encoded)
        while index < length:
            shift = 0
            result = 0
            while index < length:
                b = ord(encoded[index]) - 63
                index += 1
                result |= (b & 0x1F) << shift
                shift += 5
                if b < 0x20:
                    break
            dlat = ~(result >> 1) if (result & 1) else (result >> 1)
            lat += dlat

            shift = 0
            result = 0
            while index < length:
                b = ord(encoded[index]) - 63
                index += 1
                result |= (b & 0x1F) << shift
                shift += 5
                if b < 0x20:
                    break
            dlng = ~(result >> 1) if (result & 1) else (result >> 1)
            lng += dlng
            coords.append([round(lat / 1e5, 6), round(lng / 1e5, 6)])
        return coords

    @classmethod
    def _extract_route_geometry(cls, payload: Any) -> Optional[list[list[float]]]:
        """Extract [lat, lon] road polyline from ORS JSON or GeoJSON if present."""
        if not isinstance(payload, dict):
            return None
        routes = payload.get("routes")
        if isinstance(routes, list) and len(routes) > 0 and isinstance(routes[0], dict):
            geom = routes[0].get("geometry")
            if isinstance(geom, str) and geom.strip():
                try:
                    pts = cls._decode_polyline5(geom.strip())
                    return pts if len(pts) >= 2 else None
                except Exception:
                    return None
            if isinstance(geom, dict) and isinstance(geom.get("coordinates"), list):
                pts = [
                    [round(float(c[1]), 6), round(float(c[0]), 6)]
                    for c in geom["coordinates"]
                    if isinstance(c, (list, tuple)) and len(c) >= 2
                ]
                return pts if len(pts) >= 2 else None
        features = payload.get("features")
        if isinstance(features, list) and len(features) > 0 and isinstance(features[0], dict):
            geom = features[0].get("geometry")
            if isinstance(geom, dict) and isinstance(geom.get("coordinates"), list):
                pts = [
                    [round(float(c[1]), 6), round(float(c[0]), 6)]
                    for c in geom["coordinates"]
                    if isinstance(c, (list, tuple)) and len(c) >= 2
                ]
                return pts if len(pts) >= 2 else None
        return None

    @staticmethod
    def _parse_summary(payload: Any) -> Optional[tuple[float, float]]:
        """
        Extract (distance_meters, duration_seconds) from an ORS JSON or GeoJSON response.

        Returns None if required numeric fields are missing or invalid.
        """
        if not isinstance(payload, dict):
            return None

        summary: Any = None
        routes = payload.get("routes")
        if isinstance(routes, list) and len(routes) > 0 and isinstance(routes[0], dict):
            summary = routes[0].get("summary")
        elif isinstance(payload.get("features"), list) and len(payload["features"]) > 0:
            first_feature = payload["features"][0]
            if isinstance(first_feature, dict):
                props = first_feature.get("properties")
                if isinstance(props, dict):
                    summary = props.get("summary")

        if not isinstance(summary, dict):
            return None

        distance_raw = summary.get("distance")
        duration_raw = summary.get("duration")
        if isinstance(distance_raw, bool) or isinstance(duration_raw, bool):
            return None
        if not isinstance(distance_raw, (int, float)) or not isinstance(duration_raw, (int, float)):
            return None

        dist_m = float(distance_raw)
        dur_s = float(duration_raw)
        if (
            not math.isfinite(dist_m)
            or not math.isfinite(dur_s)
            or dist_m <= 0.0
            or dur_s <= 0.0
        ):
            return None
        return dist_m, dur_s

    def fetch_route_metrics(
        self,
        origin: Coordinates,
        destination: Coordinates,
        api_key: str,
    ) -> DistanceResult:
        """Call OpenRouteService Directions API v2 and return road distance and ETA estimate."""
        if not api_key or not api_key.strip():
            return self._unavailable(
                "Road distance and travel time unavailable: OPENROUTESERVICE_API_KEY is missing."
            )

        if not origin.is_verified or not destination.is_verified:
            return self._unavailable(
                "Road distance and travel time unavailable: verified origin and destination coordinates are required."
            )

        if not (
            math.isfinite(origin.latitude)
            and math.isfinite(origin.longitude)
            and math.isfinite(destination.latitude)
            and math.isfinite(destination.longitude)
            and -90.0 <= origin.latitude <= 90.0
            and -90.0 <= destination.latitude <= 90.0
            and -180.0 <= origin.longitude <= 180.0
            and -180.0 <= destination.longitude <= 180.0
        ):
            return self._unavailable(
                "Road distance and travel time unavailable: invalid origin or destination coordinates."
            )

        cache_key: Optional[RouteCacheKey] = None
        if self.use_cache:
            cache_key = self._build_cache_key(origin, destination, api_key)
            cached = self._route_cache.get(cache_key)
            if cached is not None:
                return cached

        url = f"{self.base_url}/{self.travel_mode}"
        headers = {
            "Authorization": api_key.strip(),
            "Content-Type": "application/json; charset=utf-8",
            "Accept": "application/json, application/geo+json",
        }
        # OpenRouteService Directions API strictly expects [longitude, latitude] coordinate pairs.
        payload = {
            "coordinates": [
                [origin.longitude, origin.latitude],
                [destination.longitude, destination.latitude],
            ]
        }
        timeout = httpx.Timeout(
            connect=self.connect_timeout,
            read=self.read_timeout,
            write=self.connect_timeout,
            pool=self.connect_timeout,
        )

        try:
            client = (
                self._http_client
                if self._http_client is not None
                else _get_shared_ors_client()
            )
            response = client.post(
                url,
                json=payload,
                headers=headers,
                timeout=timeout,
            )
        except httpx.TimeoutException:
            return self._unavailable(
                "OpenRouteService routing unavailable: request timed out before returning a route."
            )
        except (httpx.RequestError, OSError):
            return self._unavailable(
                "OpenRouteService routing unavailable: network error while contacting OpenRouteService."
            )

        if response.status_code in (401, 403):
            return self._unavailable(
                f"OpenRouteService routing unavailable: invalid or unauthorized API key (HTTP {response.status_code})."
            )
        if response.status_code == 429:
            return self._unavailable(
                "OpenRouteService routing unavailable: API quota or rate limit exceeded (HTTP 429)."
            )
        if response.status_code == 410:
            return self._unavailable(
                "OpenRouteService routing unavailable: deprecated or retired endpoint URL (HTTP 410)."
            )

        try:
            data = response.json()
        except ValueError:
            return self._unavailable(
                f"OpenRouteService routing unavailable: malformed non-JSON response (HTTP {response.status_code})."
            )

        err_code, err_msg = self._extract_ors_error_code(data)
        if response.status_code == 404 or err_code in ORS_NO_ROUTE_ERROR_CODES:
            detail = f" ({err_msg})" if err_msg else ""
            return self._unavailable(
                f"OpenRouteService routing unavailable: no routable path found{detail}."
            )

        if response.status_code >= 400:
            detail = f" ({err_msg})" if err_msg else ""
            return self._unavailable(
                f"OpenRouteService routing unavailable: Directions API returned HTTP {response.status_code}{detail}."
            )

        parsed = self._parse_summary(data)
        if parsed is None:
            routes = data.get("routes") if isinstance(data, dict) else None
            if isinstance(routes, list) and len(routes) == 0:
                return self._unavailable(
                    "OpenRouteService routing unavailable: no route returned between origin and destination."
                )
            return self._unavailable(
                "OpenRouteService routing unavailable: malformed route summary in API response."
            )

        distance_meters, duration_seconds = parsed
        road_km = round(distance_meters / 1000.0, 2)
        duration_minutes = (
            max(1, math.ceil(duration_seconds / 60.0))
            if duration_seconds > 0.0
            else 0
        )
        geometry_pts = self._extract_route_geometry(data)

        result = DistanceResult(
            available=True,
            distance_type="road_routing",
            straight_line_distance_km=None,
            road_distance_km=road_km,
            estimated_travel_time_minutes=duration_minutes,
            is_live_maps_data=True,
            provider=self.provider_name,
            travel_mode=self.travel_mode,
            route_geometry=geometry_pts,
            message=(
                f"Estimated road distance ({road_km} km) and travel time ({duration_minutes} min) "
                f"via OpenRouteService ({self.travel_mode} route-based estimate, not live traffic prediction)."
            ),
        )
        if self.use_cache and cache_key is not None:
            self._route_cache.set(cache_key, result)
        return result


class OsmNominatimGeocodingProvider:
    """Backend locality geocoder using OpenStreetMap Nominatim with Photon fallback."""

    provider_name = "osm_nominatim"

    def __init__(
        self,
        timeout_seconds: float = 6.0,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        self.timeout_seconds = timeout_seconds
        self._http_client = http_client

    @staticmethod
    def _within_bounds(
        lat: float,
        lon: float,
        scope_bounds: Optional[tuple[float, float, float, float]],
    ) -> bool:
        if scope_bounds is None:
            return True
        min_lat, max_lat, min_lon, max_lon = scope_bounds
        return min_lat <= lat <= max_lat and min_lon <= lon <= max_lon

    @staticmethod
    def _build_validated_coords(lat: float, lon: float) -> Optional[Coordinates]:
        if not (math.isfinite(lat) and math.isfinite(lon)):
            return None
        try:
            return Coordinates(latitude=round(lat, 7), longitude=round(lon, 7), is_verified=True)
        except Exception:
            return None

    def _try_nominatim(
        self,
        client: httpx.Client,
        search_query: str,
        scope_bounds: Optional[tuple[float, float, float, float]],
    ) -> Optional[GeocodingResult]:
        response = client.get(
            NOMINATIM_SEARCH_URL,
            params={
                "q": search_query,
                "format": "jsonv2",
                "limit": 5,
                "addressdetails": 1,
                "countrycodes": "in",
            },
            headers={"User-Agent": "WANDER-AI/1.0 (Belagavi Context Engine)"},
        )
        if response.status_code != 200:
            return None
        items = response.json()
        if not isinstance(items, list):
            return None

        rejected_broad_types = {"state", "country", "state_district", "county", "region"}
        for item in items:
            if not isinstance(item, dict):
                continue
            addresstype = str(item.get("addresstype") or item.get("type") or "").lower()
            if addresstype in rejected_broad_types:
                continue
            try:
                lat = float(item["lat"])
                lon = float(item["lon"])
            except (KeyError, TypeError, ValueError):
                continue
            if not self._within_bounds(lat, lon, scope_bounds):
                continue
            coords = self._build_validated_coords(lat, lon)
            if coords is None:
                continue
            osm_type = str(item.get("osm_type") or "").lower()
            osm_id = item.get("osm_id")
            osm_url = (
                f"https://www.openstreetmap.org/{osm_type}/{osm_id}"
                if osm_type in {"node", "way", "relation"} and osm_id
                else None
            )
            label = str(item.get("display_name") or item.get("name") or search_query)
            return GeocodingResult(
                resolved=True,
                coordinates=coords,
                provider="osm_nominatim",
                resolved_label=label,
                source_name="OpenStreetMap Nominatim",
                source_url=osm_url,
                message=f"Resolved starting location via OpenStreetMap Nominatim ({label}).",
            )
        return None

    def _try_photon(
        self,
        client: httpx.Client,
        search_query: str,
        scope_bounds: Optional[tuple[float, float, float, float]],
    ) -> Optional[GeocodingResult]:
        response = client.get(
            PHOTON_SEARCH_URL,
            params={"q": search_query, "limit": 5},
            headers={"User-Agent": "WANDER-AI/1.0 (Belagavi Context Engine)"},
        )
        if response.status_code != 200:
            return None
        payload = response.json()
        features = payload.get("features") if isinstance(payload, dict) else None
        if not isinstance(features, list):
            return None

        osm_type_map = {"N": "node", "W": "way", "R": "relation"}
        allowed_values = {
            "suburb",
            "neighbourhood",
            "quarter",
            "locality",
            "town",
            "city",
            "village",
            "hamlet",
            "road",
            "amenity",
            "tourism",
            "bus_station",
            "railway",
            "station",
        }
        for feat in features:
            if not isinstance(feat, dict):
                continue
            props = feat.get("properties") or {}
            geom = feat.get("geometry") or {}
            raw_coords = geom.get("coordinates")
            if not isinstance(raw_coords, list) or len(raw_coords) < 2:
                continue
            osm_value = str(props.get("osm_value") or "").lower()
            if osm_value and osm_value not in allowed_values and props.get("type") in {"state", "county", "country"}:
                continue
            try:
                lon = float(raw_coords[0])
                lat = float(raw_coords[1])
            except (TypeError, ValueError):
                continue
            if not self._within_bounds(lat, lon, scope_bounds):
                continue
            coords = self._build_validated_coords(lat, lon)
            if coords is None:
                continue
            osm_type = osm_type_map.get(str(props.get("osm_type") or "").upper())
            osm_id = props.get("osm_id")
            osm_url = (
                f"https://www.openstreetmap.org/{osm_type}/{osm_id}"
                if osm_type and osm_id
                else None
            )
            label_parts = [
                str(props.get(k))
                for k in ("name", "city", "county", "state")
                if props.get(k)
            ]
            label = ", ".join(dict.fromkeys(label_parts)) or search_query
            return GeocodingResult(
                resolved=True,
                coordinates=coords,
                provider="osm_photon",
                resolved_label=label,
                source_name="OpenStreetMap Photon",
                source_url=osm_url,
                message=f"Resolved starting location via OpenStreetMap Photon ({label}).",
            )
        return None

    def geocode(
        self,
        query: str,
        scope_bounds: Optional[tuple[float, float, float, float]] = None,
    ) -> GeocodingResult:
        if self._http_client is None and os.getenv("PYTEST_CURRENT_TEST"):
            return GeocodingResult(
                resolved=False,
                message=(
                    "Live locality geocoding is disabled during automated offline tests; "
                    "use Browser GPS or inject a geocoding provider."
                ),
            )

        def _run_with_client(client: httpx.Client) -> GeocodingResult:
            for fetcher in (self._try_nominatim, self._try_photon):
                try:
                    found = fetcher(client, query, scope_bounds)
                    if found is not None and found.resolved:
                        return found
                except (httpx.TimeoutException, httpx.RequestError, ValueError):
                    continue
            return GeocodingResult(
                resolved=False,
                message=(
                    f"Could not resolve '{query}' to verified starting coordinates. "
                    "Please click 'Use My Browser GPS' or enter a specific supported Belagavi locality "
                    "(for example: 'Tilakwadi, Belagavi', 'Hindwadi, Belagavi', or 'Gokak, Belagavi')."
                ),
            )

        if self._http_client is not None:
            return _run_with_client(self._http_client)
        return _run_with_client(_get_shared_geocoding_client())


OSRM_PUBLIC_BASE_URL = "https://router.project-osrm.org/route/v1"


class OsrmPublicRoutingProvider:
    """
    Key-free OpenStreetMap OSRM road-routing adapter used in live runtime when
    OPENROUTESERVICE_API_KEY is not configured.
    """

    provider_name = "osrm_openstreetmap"

    def __init__(
        self,
        travel_mode: str = "driving",
        base_url: str = OSRM_PUBLIC_BASE_URL,
        http_client: Optional[httpx.Client] = None,
        use_cache: Optional[bool] = None,
        route_cache: Optional[RouteTTLCache] = None,
    ) -> None:
        self.travel_mode = travel_mode
        self.base_url = base_url.rstrip("/")
        self._http_client = http_client
        if use_cache is None:
            self.use_cache = True if (route_cache is not None or http_client is None) else False
        else:
            self.use_cache = use_cache
        self._route_cache = route_cache if route_cache is not None else _DEFAULT_ROUTE_CACHE

    def _unavailable(self, message: str) -> DistanceResult:
        return DistanceResult(
            available=False,
            distance_type="unavailable",
            straight_line_distance_km=None,
            road_distance_km=None,
            estimated_travel_time_minutes=None,
            is_live_maps_data=False,
            provider=self.provider_name,
            travel_mode=self.travel_mode,
            route_geometry=None,
            message=message,
        )

    def fetch_route_metrics(
        self,
        origin: Coordinates,
        destination: Coordinates,
        api_key: str = "",
    ) -> DistanceResult:
        if not origin.is_verified or not destination.is_verified:
            return self._unavailable(
                "Road distance and travel time unavailable: verified origin and destination coordinates are required."
            )

        cache_key: Optional[RouteCacheKey] = None
        if self.use_cache:
            cache_key = (
                self.provider_name,
                self.base_url,
                self.travel_mode,
                "osrm",
                round(origin.latitude, 6),
                round(origin.longitude, 6),
                round(destination.latitude, 6),
                round(destination.longitude, 6),
            )
            cached = self._route_cache.get(cache_key)
            if cached is not None:
                return cached

        url = (
            f"{self.base_url}/{self.travel_mode}/"
            f"{origin.longitude},{origin.latitude};{destination.longitude},{destination.latitude}"
        )
        try:
            client = (
                self._http_client
                if self._http_client is not None
                else _get_shared_ors_client()
            )
            response = client.get(
                url,
                params={"overview": "full", "geometries": "geojson"},
                headers={"User-Agent": "WANDER-AI/1.0 (Belagavi Context Engine)"},
            )
        except httpx.TimeoutException:
            return self._unavailable("OSRM routing unavailable: request timed out.")
        except (httpx.RequestError, OSError):
            return self._unavailable("OSRM routing unavailable: network error while contacting OSRM.")

        if response.status_code >= 400:
            return self._unavailable(
                f"OSRM routing unavailable: returned HTTP {response.status_code}."
            )

        try:
            data = response.json()
        except ValueError:
            return self._unavailable("OSRM routing unavailable: invalid JSON response.")

        routes = data.get("routes") if isinstance(data, dict) else None
        if not isinstance(routes, list) or len(routes) == 0 or not isinstance(routes[0], dict):
            return self._unavailable("OSRM routing unavailable: no drivable route found.")

        route0 = routes[0]
        dist_raw = route0.get("distance")
        dur_raw = route0.get("duration")
        if (
            not isinstance(dist_raw, (int, float))
            or not isinstance(dur_raw, (int, float))
            or dist_raw <= 0
            or dur_raw <= 0
        ):
            return self._unavailable("OSRM routing unavailable: malformed distance/duration.")

        road_km = round(float(dist_raw) / 1000.0, 2)
        duration_minutes = max(1, math.ceil(float(dur_raw) / 60.0))

        geom_pts: Optional[list[list[float]]] = None
        geom = route0.get("geometry")
        if isinstance(geom, dict) and isinstance(geom.get("coordinates"), list):
            pts = [
                [round(float(c[1]), 6), round(float(c[0]), 6)]
                for c in geom["coordinates"]
                if isinstance(c, (list, tuple)) and len(c) >= 2
            ]
            if len(pts) >= 2:
                geom_pts = pts

        result = DistanceResult(
            available=True,
            distance_type="road_routing",
            straight_line_distance_km=None,
            road_distance_km=road_km,
            estimated_travel_time_minutes=duration_minutes,
            is_live_maps_data=True,
            provider=self.provider_name,
            travel_mode=self.travel_mode,
            route_geometry=geom_pts,
            message=(
                f"Estimated road distance ({road_km} km) and travel time ({duration_minutes} min) "
                "via OpenStreetMap OSRM (route-based estimate, not live traffic prediction)."
            ),
        )
        if self.use_cache and cache_key is not None:
            self._route_cache.set(cache_key, result)
        return result


class LocationService:
    """Handles verified-coordinate distance checks, geocoding, and OpenRouteService/OSRM routing."""

    def __init__(
        self,
        config: Optional[ExternalServicesConfig] = None,
        routing_provider: Optional[MapsRoutingProvider] = None,
        geocoding_provider: Optional[GeocodingProvider] = None,
    ) -> None:
        self.config = config or load_external_services_config()
        if routing_provider is not None:
            self.routing_provider: Optional[MapsRoutingProvider] = routing_provider
        elif self._should_use_openrouteservice(self.config):
            self.routing_provider = OpenRouteServiceProvider()
        elif not os.getenv("PYTEST_CURRENT_TEST") and not self.config.maps_provider:
            # Key-free OpenStreetMap OSRM fallback in live runtime when no ORS key is configured
            self.routing_provider = OsrmPublicRoutingProvider()
        else:
            self.routing_provider = None
        self.geocoding_provider: GeocodingProvider = (
            geocoding_provider or OsmNominatimGeocodingProvider()
        )

    @staticmethod
    def _should_use_openrouteservice(config: ExternalServicesConfig) -> bool:
        """Auto-select OpenRouteServiceProvider when an ORS key or 'openrouteservice' provider is configured."""
        provider_name = (config.maps_provider or "").strip().lower()
        if provider_name == "openrouteservice" and bool(config.effective_maps_api_key):
            return True
        if not provider_name and bool(config.openrouteservice_api_key):
            return True
        return False

    @staticmethod
    def _validate_pair(
        origin: Optional[Coordinates],
        destination: Optional[Coordinates],
    ) -> Optional[str]:
        """Return an unavailability reason if coordinates are missing or unverified."""
        if origin is None or destination is None:
            return "Distance unavailable: both origin and destination coordinates are required."
        if not origin.is_verified or not destination.is_verified:
            return "Distance unavailable: verified coordinates are required for both points."
        return None

    def calculate_straight_line_distance(
        self,
        origin: Optional[Coordinates],
        destination: Optional[Coordinates],
    ) -> DistanceResult:
        """
        Calculate straight-line (Haversine) distance using verified coordinates only.

        Does NOT claim road distance or travel time.
        """
        error_reason = self._validate_pair(origin, destination)
        if error_reason is not None:
            return DistanceResult(
                available=False,
                distance_type="unavailable",
                is_live_maps_data=False,
                message=error_reason,
            )

        straight_km = haversine_km(origin, destination)  # type: ignore[arg-type]
        return DistanceResult(
            available=True,
            distance_type="straight_line_haversine",
            straight_line_distance_km=straight_km,
            road_distance_km=None,
            estimated_travel_time_minutes=None,
            is_live_maps_data=False,
            provider=None,
            message=(
                "Calculated straight-line (Haversine) distance from verified coordinates. "
                "Road distance and travel time require a configured Maps/routing provider."
            ),
        )

    def get_route_distance_and_time(
        self,
        origin: Optional[Coordinates],
        destination: Optional[Coordinates],
    ) -> DistanceResult:
        """
        Retrieve road distance and travel time from a configured Maps/routing provider.

        Explicitly returns an unavailable result when Maps configuration or verified
        coordinates are missing.
        """
        error_reason = self._validate_pair(origin, destination)
        active_provider = self.config.effective_maps_provider
        active_key = self.config.effective_maps_api_key
        if error_reason is not None:
            return DistanceResult(
                available=False,
                distance_type="unavailable",
                is_live_maps_data=False,
                provider=active_provider,
                message=error_reason,
            )

        if not active_key:
            if isinstance(self.routing_provider, OsrmPublicRoutingProvider):
                return self.routing_provider.fetch_route_metrics(
                    origin=origin,  # type: ignore[arg-type]
                    destination=destination,  # type: ignore[arg-type]
                    api_key="",
                )
            return DistanceResult(
                available=False,
                distance_type="unavailable",
                is_live_maps_data=False,
                provider=active_provider,
                message=(
                    "Road distance and travel time unavailable: "
                    "OPENROUTESERVICE_API_KEY / MAPS_API_KEY is not configured."
                ),
            )

        if not active_provider and self.routing_provider is None:
            return DistanceResult(
                available=False,
                distance_type="unavailable",
                is_live_maps_data=False,
                provider=None,
                message=(
                    "Road distance and travel time unavailable: "
                    "MAPS_PROVIDER / OPENROUTESERVICE_API_KEY is not configured."
                ),
            )

        if self.routing_provider is None:
            return DistanceResult(
                available=False,
                distance_type="unavailable",
                is_live_maps_data=False,
                provider=active_provider,
                message=(
                    f"Maps provider '{active_provider}' is configured, "
                    "but no live routing adapter has been connected yet."
                ),
            )

        return self.routing_provider.fetch_route_metrics(
            origin=origin,  # type: ignore[arg-type]
            destination=destination,  # type: ignore[arg-type]
            api_key=active_key,
        )

    def geocode_location(
        self,
        location_text: str,
        scope_bounds: Optional[tuple[float, float, float, float]] = BELAGAVI_GEOCODING_BOUNDS,
    ) -> GeocodingResult:
        """
        Resolve a user starting location text into validated Coordinates without inventing defaults.
        Broad district-only strings (e.g. 'Belagavi') are rejected for point geocoding so a
        district centroid is never mistaken for the user's exact street origin.
        """
        cleaned = re.sub(r"\s+", " ", location_text.strip())
        if len(cleaned) < 2:
            return GeocodingResult(
                resolved=False,
                message="Starting location is too short to geocode; use Browser GPS or enter a specific locality.",
            )

        norm_lower = re.sub(r"[,.-]+", " ", cleaned.lower())
        norm_lower = re.sub(r"\s+", " ", norm_lower).strip()
        if norm_lower in _GENERIC_DISTRICT_LOCATION_TERMS:
            return GeocodingResult(
                resolved=False,
                message=(
                    f"'{cleaned}' refers to the wider Belagavi district rather than a specific starting point. "
                    "Click 'Use My Browser GPS' or enter a specific locality (such as 'Tilakwadi, Belagavi') "
                    "to compute road distance and travel time."
                ),
            )

        mh_border_terms = {"amboli", "chandgad", "tilari", "tillari", "kitwad", "sundi"}
        if scope_bounds is None:
            # Nationwide Indian / global geocoding without forcing Belagavi onto queries
            search_query = f"{cleaned}, India" if "india" not in norm_lower else cleaned
        elif any(t in norm_lower for t in mh_border_terms):
            search_query = (
                f"{cleaned}, Maharashtra, India"
                if "maharashtra" not in norm_lower
                else cleaned
            )
        elif "belagavi" not in norm_lower and "belgaum" not in norm_lower:
            search_query = f"{cleaned}, Belagavi, Karnataka, India"
        elif "karnataka" not in norm_lower:
            search_query = f"{cleaned}, Karnataka, India"
        else:
            search_query = cleaned

        return self.geocoding_provider.geocode(search_query, scope_bounds=scope_bounds)
