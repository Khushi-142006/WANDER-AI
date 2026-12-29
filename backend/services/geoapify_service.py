"""
Geoapify Geocoding & Tourist Attraction Discovery service for WANDER-AI.

Covers Belagavi, Karnataka, and All-India tourist destinations with local JSON
caching, IPv4 transport (avoiding Windows IPv6 connect timeouts), and strict
coordinate validation. Never exposes API keys in logs or responses.
"""

from datetime import datetime, timedelta, timezone
import json
import logging
import math
from pathlib import Path
import re
from typing import Any, Optional

import httpx

from services.config import get_clean_env

logger = logging.getLogger(__name__)

GEOAPIFY_GEOCODE_URL = "https://api.geoapify.com/v1/geocode/search"
GEOAPIFY_PLACES_URL = "https://api.geoapify.com/v2/places"
NOMINATIM_SEARCH_URL = "https://nominatim.openstreetmap.org/search"
OVERPASS_API_URL = "https://overpass-api.de/api/interpreter"
TOURIST_CATEGORIES = "tourism.sights,tourism.attraction,heritage,entertainment.museum"
CATEGORY_FILTER_MAP = {
    "all": "tourism.sights,tourism.attraction,heritage,entertainment.museum,religion.place_of_worship",
    "nature": "natural,natural.water,natural.forest,natural.mountain,leisure.park,tourism.sights",
    "food": "catering.cafe,catering.restaurant,catering.fast_food",
    "adventure": "sport,entertainment.activity_park,entertainment.theme_park,tourism.attraction",
    "unique": "entertainment.museum,entertainment.culture,entertainment.planetarium,tourism.attraction",
    "temples": "religion.place_of_worship",
    "historical": "heritage,tourism.sights,entertainment.museum",
    "heritage": "heritage,tourism.sights,entertainment.museum",
}
DEFAULT_CACHE_PATH = (
    Path(__file__).resolve().parents[1] / "data" / "geoapify_cache.json"
)


class GeoapifyServiceError(Exception):
    """Domain error raised when Geoapify is unconfigured or fails."""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def validate_coordinates(lat: Any, lon: Any) -> Optional[tuple[float, float]]:
    try:
        lat_f = float(lat)
        lon_f = float(lon)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(lat_f) and math.isfinite(lon_f)):
        return None
    if not (-90.0 <= lat_f <= 90.0 and -180.0 <= lon_f <= 180.0):
        return None
    return lat_f, lon_f


def _format_category(raw_categories: list[str] | None) -> str:
    if not raw_categories:
        return "Tourist Attraction"
    preferred = [
        c for c in raw_categories
        if c.startswith(("tourism.", "heritage", "entertainment.museum"))
    ]
    chosen = preferred[-1] if preferred else raw_categories[0]
    return chosen.split(".")[-1].replace("_", " ").strip().title() or "Tourist Attraction"


class GeoapifyService:
    """Queries Geoapify for Indian/Karnataka tourist attractions with 24h file caching."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        cache_path: Path = DEFAULT_CACHE_PATH,
        timeout_seconds: float = 12.0,
        transport: Optional[httpx.BaseTransport] = None,
        allow_osm_fallback: bool = False,
    ) -> None:
        self.api_key = (
            api_key if api_key is not None else (get_clean_env("GEOAPIFY_API_KEY") or "")
        ).strip()
        self.cache_path = cache_path
        self.timeout_seconds = timeout_seconds
        self._transport = transport
        self.allow_osm_fallback = allow_osm_fallback

    def _ensure_api_key(self) -> None:
        if not self.api_key or self.api_key == "your_geoapify_api_key_here":
            raise GeoapifyServiceError(
                status_code=503,
                detail="GEOAPIFY_API_KEY is not configured in /Users/khushi/WANDER-AI-INTEGRATED/backend/.env.",
            )

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key and self.api_key != "your_geoapify_api_key_here")

    def _discover_via_osm_overpass(
        self,
        destination: str,
        category_key: str = "all",
        radius_meters: int = 18000,
        limit: int = 24,
    ) -> dict[str, Any]:
        """Fallback open-access discovery via OSM Nominatim + Overpass when GEOAPIFY_API_KEY is absent."""
        transport = self._transport or httpx.HTTPTransport(local_address="0.0.0.0", retries=1)
        clean_q = destination.strip()
        nom_q = clean_q if "india" in clean_q.lower() else f"{clean_q}, India"
        try:
            with httpx.Client(
                timeout=self.timeout_seconds,
                transport=transport,
                headers={"User-Agent": "WANDER-AI/1.0 (India Travel Discovery)"},
            ) as client:
                nresp = client.get(
                    NOMINATIM_SEARCH_URL,
                    params={"q": nom_q, "format": "jsonv2", "limit": 1, "addressdetails": 1},
                )
                nresp.raise_for_status()
                hits = nresp.json()
                if not hits:
                    raise GeoapifyServiceError(404, f"Place '{clean_q}' not found via OpenStreetMap Nominatim.")
                top = hits[0]
                coords = validate_coordinates(top.get("lat"), top.get("lon"))
                if coords is None:
                    raise GeoapifyServiceError(502, f"Invalid Nominatim coordinates returned for '{clean_q}'.")
                lat, lon = coords
                addr = top.get("address") or {}
                city_label = addr.get("city") or addr.get("town") or addr.get("state_district") or addr.get("state") or clean_q
                state_label = addr.get("state")

                if category_key == "food":
                    tag_filters = [
                        f'nwr["amenity"~"cafe|restaurant"](around:{radius_meters},{lat},{lon});',
                    ]
                elif category_key == "nature":
                    tag_filters = [
                        f'nwr["waterway"="waterfall"](around:{radius_meters},{lat},{lon});',
                        f'nwr["natural"~"waterfall|peak|beach|lake|wood"](around:{radius_meters},{lat},{lon});',
                        f'nwr["leisure"="park"](around:{radius_meters},{lat},{lon});',
                    ]
                elif category_key == "temples":
                    tag_filters = [
                        f'nwr["amenity"="place_of_worship"](around:{radius_meters},{lat},{lon});',
                    ]
                elif category_key in ("heritage", "historical"):
                    tag_filters = [
                        f'nwr["historic"~"monument|fort|castle|ruins|memorial"](around:{radius_meters},{lat},{lon});',
                        f'nwr["tourism"="museum"](around:{radius_meters},{lat},{lon});',
                    ]
                elif category_key in ("adventure", "unique"):
                    tag_filters = [
                        f'nwr["tourism"~"theme_park|zoo|museum|viewpoint|attraction"](around:{radius_meters},{lat},{lon});',
                        f'nwr["leisure"~"amusement_arcade|sports_centre|water_park"](around:{radius_meters},{lat},{lon});',
                    ]
                else:
                    tag_filters = [
                        f'nwr["tourism"~"attraction|museum|viewpoint|monument"](around:{radius_meters},{lat},{lon});',
                        f'nwr["historic"~"fort|monument|memorial|ruins"](around:{radius_meters},{lat},{lon});',
                        f'nwr["amenity"="place_of_worship"](around:{radius_meters},{lat},{lon});',
                        f'nwr["waterway"="waterfall"](around:{radius_meters},{lat},{lon});',
                        f'nwr["amenity"~"cafe|restaurant"](around:{radius_meters},{lat},{lon});',
                    ]

                overpass_ql = f"[out:json][timeout:12];({''.join(tag_filters)});out center {min(60, limit * 2)};"
                oresp = client.post(OVERPASS_API_URL, data={"data": overpass_ql})
                oresp.raise_for_status()
                odata = oresp.json()
        except GeoapifyServiceError:
            raise
        except httpx.TimeoutException as exc:
            raise GeoapifyServiceError(504, "OpenStreetMap Overpass discovery timed out.") from exc
        except httpx.HTTPError as exc:
            raise GeoapifyServiceError(502, "Unable to reach OpenStreetMap Nominatim/Overpass.") from exc

        parsed: list[dict[str, Any]] = []
        seen_spots: set[tuple[str, float, float]] = set()
        for el in odata.get("elements") or []:
            tags = el.get("tags") or {}
            name = (tags.get("name:en") or tags.get("name") or "").strip()
            el_lat = el.get("lat") if el.get("lat") is not None else (el.get("center") or {}).get("lat")
            el_lon = el.get("lon") if el.get("lon") is not None else (el.get("center") or {}).get("lon")
            ecoords = validate_coordinates(el_lat, el_lon)
            if ecoords is None or len(name) < 3 or not re.search(r"[A-Za-z]{2,}", name):
                continue
            spot_key = (name.lower(), round(ecoords[0], 3), round(ecoords[1], 3))
            if spot_key in seen_spots:
                continue
            seen_spots.add(spot_key)

            raw_cat = (
                "Waterfall"
                if tags.get("waterway") == "waterfall" or tags.get("natural") == "waterfall"
                else tags.get("historic")
                or tags.get("tourism")
                or tags.get("amenity")
                or tags.get("leisure")
                or tags.get("natural")
                or "Tourist Attraction"
            )
            cat_label = str(raw_cat).replace("_", " ").strip().title()
            parsed.append(
                {
                    "external_id": f"osm:{el.get('type','node')}:{el.get('id')}",
                    "name": name,
                    "city": (tags.get("addr:city") or city_label).strip(),
                    "state": state_label,
                    "category": cat_label,
                    "latitude": ecoords[0],
                    "longitude": ecoords[1],
                    "address": tags.get("addr:full") or tags.get("addr:street") or f"{city_label}{f', {state_label}' if state_label else ''}",
                    "opening_hours": tags.get("opening_hours"),
                    "data_source": "openstreetmap_overpass",
                }
            )
            if len(parsed) >= limit:
                break

        return {
            "destination": top.get("display_name") or city_label,
            "center": {
                "display_name": top.get("display_name") or city_label,
                "city": city_label,
                "state": state_label,
                "lat": lat,
                "lon": lon,
                "place_id": f"osm:{top.get('osm_type','')}:{top.get('osm_id','')}",
            },
            "attractions": parsed,
            "provider_used": "openstreetmap_overpass",
            "cached_at": datetime.now(timezone.utc).isoformat(),
        }

    def _get_json(self, url: str, params: dict[str, Any]) -> dict[str, Any]:
        self._ensure_api_key()
        transport = self._transport or httpx.HTTPTransport(local_address="0.0.0.0", retries=1)
        try:
            with httpx.Client(timeout=self.timeout_seconds, transport=transport) as client:
                response = client.get(url, params={**params, "apiKey": self.api_key})
        except httpx.TimeoutException as exc:
            raise GeoapifyServiceError(504, "Geoapify request timed out.") from exc
        except httpx.HTTPError as exc:
            raise GeoapifyServiceError(502, "Unable to reach Geoapify API.") from exc

        if response.status_code in (401, 403):
            raise GeoapifyServiceError(502, "Geoapify API key was rejected.")
        if response.status_code >= 400:
            raise GeoapifyServiceError(502, f"Geoapify error (HTTP {response.status_code}).")
        return response.json()

    def geocode_place(self, query_text: str, country_bias: str = "countrycode:in") -> dict[str, Any]:
        params: dict[str, Any] = {
            "text": query_text,
            "limit": 1,
            "lang": "en",
            "format": "json",
        }
        if country_bias:
            params["filter"] = country_bias

        data = self._get_json(GEOAPIFY_GEOCODE_URL, params)
        results = data.get("results") or []
        if not results and country_bias:
            # Fallback without country filter if user searched internationally or formatted differently
            params.pop("filter", None)
            data = self._get_json(GEOAPIFY_GEOCODE_URL, params)
            results = data.get("results") or []

        if not results:
            raise GeoapifyServiceError(404, f"Place '{query_text}' not found via Geoapify.")

        top = results[0]
        coords = validate_coordinates(top.get("lat"), top.get("lon"))
        if coords is None:
            raise GeoapifyServiceError(502, f"Invalid coordinates returned for '{query_text}'.")

        return {
            "display_name": top.get("formatted") or top.get("city") or query_text.strip(),
            "city": top.get("city") or top.get("county") or top.get("state") or query_text.strip(),
            "state": top.get("state"),
            "lat": coords[0],
            "lon": coords[1],
            "place_id": top.get("place_id"),
        }

    def fetch_places_around(
        self,
        lat: float,
        lon: float,
        destination_label: str,
        radius_meters: int = 18000,
        limit: int = 25,
        category_key: str = "all",
    ) -> list[dict[str, Any]]:
        categories = CATEGORY_FILTER_MAP.get(category_key, TOURIST_CATEGORIES)
        data = self._get_json(
            GEOAPIFY_PLACES_URL,
            {
                "categories": categories,
                "filter": f"circle:{lon},{lat},{radius_meters}",
                "bias": f"proximity:{lon},{lat}",
                "lang": "en",
                "limit": limit,
            },
        )
        parsed: list[dict[str, Any]] = []
        seen_spots: set[tuple[str, float, float]] = set()
        for feat in data.get("features") or []:
            props = feat.get("properties") or {}
            geom = (feat.get("geometry") or {}).get("coordinates") or []
            raw_lat = props.get("lat") if props.get("lat") is not None else (geom[1] if len(geom) >= 2 else None)
            raw_lon = props.get("lon") if props.get("lon") is not None else (geom[0] if len(geom) >= 2 else None)
            coords = validate_coordinates(raw_lat, raw_lon)
            name = (props.get("name") or "").strip()
            if coords is None or len(name) < 3 or not re.search(r"[A-Za-z]{2,}", name):
                continue

            spot_key = (name.lower(), round(coords[0], 3), round(coords[1], 3))
            if spot_key in seen_spots:
                continue
            seen_spots.add(spot_key)

            place_id = (props.get("place_id") or "").strip() or f"geo:{name.lower()}:{coords[0]:.4f}:{coords[1]:.4f}"
            parsed.append(
                {
                    "external_id": place_id,
                    "name": name,
                    "city": (props.get("city") or props.get("county") or destination_label).strip(),
                    "state": (props.get("state") or "").strip() or None,
                    "category": _format_category(props.get("categories")),
                    "latitude": coords[0],
                    "longitude": coords[1],
                    "address": props.get("formatted") or props.get("address_line2") or None,
                    "opening_hours": props.get("opening_hours") or props.get("datasource", {}).get("raw", {}).get("opening_hours"),
                    "data_source": "geoapify",
                }
            )
        return parsed

    def _load_cache(self) -> dict[str, Any]:
        if not self.cache_path.exists():
            return {}
        try:
            return json.loads(self.cache_path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _save_cache(self, cache: dict[str, Any]) -> None:
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.cache_path.write_text(json.dumps(cache, indent=2), encoding="utf-8")

    def discover_destination(
        self,
        destination: str,
        ttl_hours: int = 24,
        force_refresh: bool = False,
        category_key: str = "all",
    ) -> dict[str, Any]:
        key = f"{destination.strip().lower()}|{category_key}"
        cache = self._load_cache()
        now = datetime.now(timezone.utc)

        if not force_refresh and key in cache:
            entry = cache[key]
            try:
                cached_dt = datetime.fromisoformat(entry["cached_at"])
                if now - cached_dt <= timedelta(hours=ttl_hours):
                    return {**entry, "cached": True}
            except Exception:
                pass

        if not self.is_configured and self.allow_osm_fallback:
            entry = self._discover_via_osm_overpass(
                destination=destination.strip(),
                category_key=category_key,
            )
            cache[key] = entry
            self._save_cache(cache)
            return {**entry, "cached": False}

        center = self.geocode_place(destination.strip())
        attractions = self.fetch_places_around(
            lat=center["lat"],
            lon=center["lon"],
            destination_label=center["city"],
            category_key=category_key,
        )
        entry = {
            "destination": center["display_name"],
            "center": center,
            "attractions": attractions,
            "provider_used": "geoapify",
            "cached_at": now.isoformat(),
        }
        cache[key] = entry
        self._save_cache(cache)
        return {**entry, "cached": False}
