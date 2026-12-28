# WANDER-AI — Feature 1: Real-Time Context Engine

**"What Can I Do Right Now?"**

WANDER-AI is an intelligent travel recommendation and crowd prediction system. This repository implements **Feature 1 ("What Can I Do Right Now?" – Real-Time Context Engine)** using a **deterministic, rule-based recommendation engine** (not machine learning). It filters and ranks places and experiences based on location, available time, per-person budget, group size, interests, facilities, and available weather/distance context.

Feature 1 supports:
- **Experimental Real-World Belagavi Preview (`POST /belagavi-preview-recommendations`):** Isolated endpoint backed by **18** curated Belagavi district venues and **4** GAMEBREW gaming offerings (`is_sample_data: false`), with source citations, published opening-hours compatibility checks, and OpenRouteService (`https://api.heigit.org/openrouteservice/v2/directions`) road-route estimates when `OPENROUTESERVICE_API_KEY` is configured in `backend/.env`.
- **Sample/Demo Venue + Offering Discovery (`POST /venue-recommendations`):** Models fictional sample venues separately from offerings (`15` venues, `14` offerings, `is_sample_data: true`) across **Nature & Tourist Places**, **Food & Cafés**, **Adventure & Fun**, and **Unique Experiences**, plus **Surprise Me** cross-category discovery.
- **Preserved Legacy Activity API (`GET /activities`, `POST /recommendations`):** Maintains backward compatibility for **Adventure Finder**, **Themed Experience Finder**, and **Activity Finder**.

> **Important Notes:**
> - `frontend-test/` is a **temporary React testing interface** built solely to verify Feature 1 endpoints in a browser. The final production frontend is developed separately.
> - **Feature 2 (Crowd Prediction)** is a separate development responsibility and is **not** implemented in this repository.

---

## Current Implementation Scope

- **Implemented:**
  - FastAPI backend with CORS configuration and interactive Swagger documentation (`/docs`)
  - Pydantic v2 schemas for both legacy `Activity` models and Stage 8 `Venue` + `Offering` models (`Decimal` pricing, tri-state facilities, verification status)
  - Clearly labeled sample/demo datasets:
    - `backend/data/sample_venues_offerings.json` (`6` venues, `7` offerings)
    - `backend/data/sample_activities.json` (`9` legacy activities)
    - `backend/data/legacy_adapter.py` projecting the 9 legacy records into `Venue` + `Offering` objects for a combined, integrity-checked dataset of **15 venues** and **14 offerings**
  - `POST /belagavi-preview-recommendations` (isolated experimental real-world Belagavi discovery, 18 curated venues & 4 verified hourly offerings)
  - `POST /venue-recommendations` (`VenueRecommendationService` + `pricing_service` sample/demo dataset)
  - `GET /activities` and `POST /recommendations` (preserved legacy endpoints)
  - `OpenRouteServiceProvider` (`https://api.heigit.org/openrouteservice/v2/directions`) for backend-only road-route estimates (`route_estimates_available` / `partial_only` / `unavailable`), `opening_hours_service` (`Asia/Kolkata`), and `WeatherService` unavailable fallback
  - Automated `pytest` suite (`132` tests covering schemas, provenance, opening hours, tiered direct/related/fallback matching, `data_confidence`, mocked ORS routing & failures, pricing, services, and API routes)
  - Temporary Vite + React testing console (`frontend-test/`)
- **Not in this scope:**
  - Database persistence or user authentication
  - Live Weather API, live traffic predictions, live venue open/closed clocks, or real-time slot booking
  - Multi-destination routing or Feature 2 (Crowd Prediction)

---

## Technology Stack

- **Backend:** Python 3.13, FastAPI, Uvicorn, Pydantic v2 (`Decimal`), `python-dotenv`, `httpx`
- **Testing:** `pytest` + FastAPI `TestClient`
- **Temporary Testing Frontend:** React (`19.x`), JavaScript, CSS, Fetch API (bundled locally with Vite `6.x`)

---

## Project Structure

```text
WANDER-AI/
├── backend/
│   ├── main.py                                # FastAPI app setup, CORS, /, /health, routers
│   ├── requirements.txt                       # Backend Python dependencies
│   ├── .env.example                           # Example environment variables (no real secrets)
│   ├── data/
│   │   ├── __init__.py
│   │   ├── legacy_adapter.py                  # Maps 9 legacy activities to Venue + Offering
│   │   ├── loader.py                          # Legacy activity JSON loader
│   │   ├── sample_activities.json             # 9 sample/demo legacy activities
│   │   ├── sample_venues_offerings.json       # 6 sample venues & 7 sample offerings
│   │   └── venue_loader.py                    # VenueDataset validation & integrity checks
│   ├── models/
│   │   ├── __init__.py
│   │   └── schemas.py                         # Legacy + Stage 8 Venue/Offering Pydantic schemas
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── activities.py                      # GET /activities endpoint
│   │   ├── recommendations.py                 # POST /recommendations legacy endpoint
│   │   └── venue_recommendations.py           # POST /venue-recommendations endpoint
│   ├── services/
│   │   ├── __init__.py
│   │   ├── config.py                          # Environment config loader (.env)
│   │   ├── location_service.py                # Verified Haversine & routing interface
│   │   ├── pricing_service.py                 # Exact Decimal pricing for all 7 pricing units
│   │   ├── recommendation_service.py          # Legacy rule-based engine
│   │   ├── venue_recommendation_service.py    # Venue + Offering rule-based engine
│   │   └── weather_service.py                 # Weather interface with unavailable fallback
│   └── tests/
│       ├── __init__.py
│       ├── conftest.py
│       ├── test_activities.py
│       ├── test_health.py
│       ├── test_recommendations.py
│       ├── test_services.py
│       ├── test_venue_data.py
│       ├── test_venue_recommendations.py
│       └── test_venue_schemas.py
├── frontend-test/                             # Temporary React testing UI (not production UI)
│   ├── .env.example                           # Optional VITE_API_BASE_URL configuration
│   ├── index.html
│   ├── package.json
│   ├── vite.config.js
│   └── src/
│       ├── App.css
│       ├── App.jsx
│       └── main.jsx
└── README.md
```

---

## Backend Setup & Startup Commands

1. Navigate to `backend/` and create/activate the virtual environment:
   ```bash
   cd backend
   python3 -m venv venv
   source venv/bin/activate
   ```
2. Install Python dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. *(Optional)* Copy `.env.example` to `.env` for local configuration:
   ```bash
   cp .env.example .env
   ```
4. Start the FastAPI server:
   ```bash
   uvicorn main:app --reload --host 127.0.0.1 --port 8000
   ```
   - Backend base URL: `http://127.0.0.1:8000`
   - Interactive Swagger docs: `http://127.0.0.1:8000/docs`

---

## Temporary React Frontend Setup & Startup Commands

In a separate terminal window (with the FastAPI backend running):

```bash
cd frontend-test
npm install
npm run dev
```

*(Optional)* Copy `frontend-test/.env.example` to `frontend-test/.env` if you want to override `VITE_API_BASE_URL` (defaults to `http://127.0.0.1:8000`).

- Vite development URL: `http://localhost:5173/`
- Production build check: `npm run build`

---

## Implemented API Endpoints

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/` | Welcome metadata, version, and links to `/docs` and `/health` |
| `GET` | `/health` | Service health status, environment, and UTC timestamp |
| `GET` | `/activities` | Lists the 9 legacy sample activities with optional `category` and `interest` query filters |
| `POST` | `/recommendations` | Legacy rule-based activity recommendation endpoint |
| `POST` | `/venue-recommendations` | Sample/demo Venue + Offering rule-based discovery endpoint (`is_sample_data: true`) |
| `POST` | `/belagavi-preview-recommendations` | Experimental real-world Belagavi district discovery endpoint (`is_sample_data: false`, no sample fallback) |
| `GET` | `/docs` | Interactive FastAPI Swagger UI |

---

## `POST /venue-recommendations` Request Contract

### Request Fields (`VenueRecommendationRequest`)

| Field | Type | Required / Default | Notes |
| :--- | :--- | :--- | :--- |
| `location` | `string` | Required (`>= 2` chars) | User's current area or city |
| `coordinates` | `Coordinates \| null` | `null` | `{ latitude, longitude, is_verified }` |
| `available_time_minutes` | `int` | Required (`1..1440`) | Total available outing minutes |
| `budget` | `Decimal` | Required (`>= 0`) | Maximum budget **per person** (INR) |
| `group_size` | `int` | Required (`1..50`) | Number of people in the group |
| `interests` | `list[string]` | `[]` | Normalized lowercase preference tags |
| `preferred_categories` | `list[DiscoveryCategory]` | `[]` | `"Nature & Tourist Places"`, `"Food & Cafés"`, `"Adventure & Fun"`, `"Unique Experiences"` |
| `surprise_me` | `bool` | `false` | Searches across all 4 categories with diversity ordering among qualifying venues |
| `selected_offering_ids` | `list[string]` | `[]` | Explicit offering IDs to evaluate/select (unknown IDs return `422`) |
| `facility_filters` | `VenueFacilityFilters` | All `null` | Tri-state (`true` / `false` / `null`) for `pet_friendly`, `wheelchair_accessible`, `parking_available`, `wifi_available`, `outdoor_seating` |
| `max_distance_km` | `float` | `15.0` (`0 < d <= 200`) | Preferred search radius in kilometers |
| `weather_condition` | `WeatherCondition \| null` | `null` | `"sunny"`, `"cloudy"`, `"rainy"`, `"windy"`, or `"any"` |
| `include_unknown_prices` | `bool` | `false` | When `true`, includes venues/offerings with unknown prices if known charges fit budget |

### Example Request

```json
{
  "location": "Sample Central Zone",
  "coordinates": null,
  "available_time_minutes": 120,
  "budget": "500.00",
  "group_size": 2,
  "interests": ["board games", "coffee"],
  "preferred_categories": [],
  "surprise_me": false,
  "selected_offering_ids": [],
  "facility_filters": {
    "pet_friendly": true,
    "wheelchair_accessible": null,
    "parking_available": null,
    "wifi_available": null,
    "outdoor_seating": null
  },
  "max_distance_km": 15.0,
  "weather_condition": null,
  "include_unknown_prices": false
}
```

---

## Pricing Behavior

- **Exact `Decimal` Arithmetic:** All monetary calculations use `Decimal`, comparing the **exact unrounded** per-person cost against `request.budget` and rounding only display totals (`ROUND_HALF_UP` to 2 decimal places).
- **Supported `PricingUnit` Types:** `free`, `per_person`, `per_group` (uncapped or ceiling-divided by `unit_capacity`), `per_table` (ceiling-divided by `unit_capacity`), `per_hour` (requiring `hourly_scope` and supporting `ceil_hour` or `exact_pro_rata`), `flat_fee`, and `unknown`.
- **Free vs. Unknown Prices:**
  - `free` explicitly has `amount = 0.00`.
  - `unknown` preserves `amount = None` (`venue_entry_group_cost = null` / `calculated_group_cost = null`) and is **never** treated as `0` or free.
- **Entry, Mandatory, Selected & Optional Offerings:**
  - Venue entry charges are applied **at most once** per visit.
  - `mandatory_offerings` and `selected_offerings` (or the engine's single default top-ranked primary offering for non-standalone venues) are included in `CostBreakdown`.
  - `optional_offerings` are displayed separately on each venue card and **never** added to the calculated visit total.
- **Known-Cost Subtotals:** When `include_unknown_prices=true` and an unknown price exists, the venue is included only if known charges do not exceed `budget`; `CostBreakdown` sets `has_unknown_price_component = true`, `is_final_total_confirmed = false`, `budget_fit_status = "conditional_partial_known_only"`, and notes that numeric totals are **known-cost subtotals only**.

---

## Travel, Schedules & Time Behavior

- **Road Distance vs. Approximate Straight-Line Proximity:** When ORS is configured and returns routes (`road_routing`), outbound, return, and `total_round_trip_distance_km` are populated; if ORS fails when configured, `distance_type` stays `"unavailable"` (`distance_km = null`, never disguising Haversine as road distance).
- **Route Statuses & User-Controlled Stay:**
  - `travel_time_status = "route_estimates_available"` (`travel_time_data_available = true`) when both outbound and return ORS estimates succeed; `"partial_only"` when only one leg succeeds (no round-trip/remaining time computed); `"unavailable"` when neither succeeds.
  - Stay duration is user-controlled (`total_outing_minutes = null` unless `planned_stay_minutes` or a timed offering is selected); `remaining_available_time_minutes = available_time_minutes - estimated_round_trip_travel_minutes` indicates time left for exploration.
  - `departure_time = "now"` uses `Asia/Kolkata`, computing `expected_arrival_at_ist` from outbound travel and checking published opening-hours compatibility (warning on `"after_closing"` without claiming live closure).

---

## Running Backend Tests

From `backend/` with the virtual environment activated:

```bash
pytest -v
```

The test suite (`132` tests) runs deterministically without external API calls or real API keys (ORS HTTP calls are mocked via `httpx.MockTransport`).

---

## Current Limitations

1. **Sample vs. Experimental Real-World Coverage:** `/venue-recommendations` serves **15 fictional sample venues / 14 sample offerings** (`is_sample_data: true`), while `/belagavi-preview-recommendations` serves **18 curated Belagavi venues / 4 verified gaming offerings** (`is_sample_data: false`) where **16 of 18** venues have verified coordinates, **8 of 18** have verified published schedules, and **17 of 18** keep unknown entry fees (reported transparently alongside per-venue `data_confidence`).
2. **Weather, Traffic & Booking Are Not Live:** Weather API, live traffic predictions, live venue open/closed status clocks, and booking slot checks are not connected.
3. **Published Hours Compatibility Is Advisory Only:** `opening_hours_verified_live` remains `false`; parsed published schedules warn when estimated `Asia/Kolkata` arrival falls outside published intervals, while qualitative/missing schedules remain `unknown_or_indeterminate`.
4. **Separate Feature & Frontend Responsibilities:** Feature 2 (Crowd Prediction) and multi-destination routing are outside this scope, and `frontend-test/` is a temporary testing UI.
