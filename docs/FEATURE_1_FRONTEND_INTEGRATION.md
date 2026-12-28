# WANDER-AI — Feature 1 Backend-to-Frontend Integration Handoff

**"What Can I Do Right Now?" — Real-Time Context Engine**

This document is the backend-to-frontend integration contract for **Feature 1** of WANDER-AI. It reflects the exact implemented FastAPI backend (`backend/`) verified at **132** automated tests passing (with mocked ORS routing; zero live external API calls in tests) and covers:
- **Experimental Real-World Belagavi Preview:** `POST /belagavi-preview-recommendations` (**18** curated Belagavi district venues, **4** verified hourly offerings)
- **Sample/Demo Context Endpoint:** `POST /venue-recommendations` (**15** combined sample venues, **14** sample offerings)
- **Preserved Legacy Endpoints:** `GET /activities`, `POST /recommendations`

> [!IMPORTANT]
> **Feature & Readiness Boundaries**
> - `POST /belagavi-preview-recommendations` is an **experimental real-world preview**, **not** a production-confirmed itinerary (live Weather API, live traffic conditions, real-time open/closed clock checks, and live booking availability are not yet connected). Road routing uses **OpenRouteService (ORS) Directions v2** on the backend when `OPENROUTESERVICE_API_KEY` is configured in `backend/.env` and both user and venue have verified coordinates, falling back cleanly to straight-line Haversine distance or unavailable status otherwise.
> - **Never expose `OPENROUTESERVICE_API_KEY`** (or any other backend secret) in `frontend-test/` or the production React frontend (`VITE_*` env vars). All routing calls run server-side only.
> - `POST /venue-recommendations` serves **fictional sample/demo data only** (`is_sample_data: true`). Never merge or present it as real-world Belagavi data.
> - **Feature 2 (Tourist Crowd Predictor)** is a separate teammate responsibility and is **not** implemented by Feature 1 endpoints.

---

## 1. API Integration Specification

### A. Local Backend Startup & Base URL

Run the FastAPI server from `backend/`:

```bash
cd backend
source venv/bin/activate
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

- **Local Base URL:** `http://127.0.0.1:8000`
- **Interactive OpenAPI / Swagger Docs:** `http://127.0.0.1:8000/docs`
- **OpenAPI JSON Schema:** `http://127.0.0.1:8000/openapi.json`

### B. CORS Configuration (`backend/main.py`)

FastAPI `CORSMiddleware` reads comma-separated origins from `CORS_ORIGINS` in `backend/.env` or defaults to:
- `http://localhost:5173` (Vite default)
- `http://127.0.0.1:5173`
- `http://localhost:3000` (CRA default)
- `http://127.0.0.1:3000`

Configured with `allow_credentials=True`, `allow_methods=["*"]`, `allow_headers=["*"]`. If your final React dev server uses a different origin/port, add it to `CORS_ORIGINS` in `backend/.env`.

### C. Exact Endpoints & HTTP Methods

| Method | Path | Purpose | Data Source |
| :--- | :--- | :--- | :--- |
| `GET` | `/` | Root metadata (`message`, `version`, `docs_url`, `health_url`) | Static app config |
| `GET` | `/health` | Backend liveness check (`status`, `service`, `environment`, `timestamp`) | Runtime process |
| `POST` | `/belagavi-preview-recommendations` | **Experimental Real-World Belagavi Discovery** (`is_sample_data: false`) | `backend/data/belagavi_venues_offerings.json` (**18** venues, **4** offerings) |
| `POST` | `/venue-recommendations` | **Sample/Demo Venue + Offering Discovery** (`is_sample_data: true`) | `sample_venues_offerings.json` + `legacy_adapter.py` (**15** venues, **14** offerings) |
| `GET` | `/activities` | Legacy activity dataset listing (`category`, `interest` query params) | `sample_activities.json` (**9** sample records) |
| `POST` | `/recommendations` | Legacy single-tier activity recommendation engine | `sample_activities.json` (**9** sample records) |

---

### D. Request Schema (`VenueRecommendationRequest`)

Both `POST /belagavi-preview-recommendations` and `POST /venue-recommendations` share the exact `VenueRecommendationRequest` Pydantic v2 schema:

| Field | Type | Required / Default | Validation Rules & Semantics |
| :--- | :--- | :--- | :--- |
| `location` | `string` | **Required** | `2–120` chars after trimming whitespace. |
| `available_time_minutes` | `integer` | **Required** | Whole number `1–1440` (total available outing minutes). |
| `budget` | `Decimal \| string \| number` | **Required** | `>= 0`. Represents **maximum budget per person** in INR. Recommend sending string decimals (e.g., `"300.00"`) or clean numbers. |
| `group_size` | `integer` | **Required** | Whole number `1–50`. Checked against venue and offering `[min_group_size, max_group_size]`. |
| `coordinates` | `Coordinates \| null` | Optional (`null`) | `{ "latitude": float (-90..90), "longitude": float (-180..180), "is_verified": bool }`. **Important:** Radius/distance filtering runs only when `is_verified: true`. |
| `interests` | `string[]` | Optional (`[]`) | Trimmed, lowercased, deduplicated tags. Used for ranking (up to `30/100` pts), not hard filtering. |
| `preferred_categories` | `DiscoveryCategory[]` | Optional (`[]`) | Unique values from: `"Nature & Tourist Places"`, `"Food & Cafés"`, `"Adventure & Fun"`, `"Unique Experiences"`. Empty `[]` searches all 4 categories. |
| `surprise_me` | `boolean` | Optional (`false`) | When `true`, searches all 4 categories (overriding category restriction) and diversifies qualifying results across categories without introducing unsuitable venues. |
| `selected_offering_ids` | `string[]` | Optional (`[]`) | Deduplicated list of offering IDs the user explicitly wants priced/selected. Unknown IDs return HTTP `422`. |
| `facility_filters` | `VenueFacilityFilters` | Optional (all `null`) | `{ "pet_friendly": bool\|null, "wheelchair_accessible": bool\|null, "parking_available": bool\|null, "wifi_available": bool\|null, "outdoor_seating": bool\|null }`. Use `null` for "don't care". |
| `max_distance_km` | `float` | Optional (`15.0`) | `> 0.0` and `<= 200.0`. Applied only when `coordinates.is_verified === true`. |
| `weather_condition` | `WeatherCondition \| null` | Optional (`null`) | `"sunny" \| "rainy" \| "cloudy" \| "windy" \| "hot" \| "cold" \| "any" \| null`. When a concrete weather condition is supplied (not `null` / `"any"`), venues with unknown `weather_suitability` (`null`) are excluded. |
| `include_unknown_prices` | `boolean` | Optional (`false`) | **Critical for Belagavi preview:** **17 of 18** Belagavi venues currently have `entry_charge.pricing_unit = "unknown"`. Leaving this `false` restricts matches to `VEN-BGM-GOKAK-FALLS` (`free`). Set `true` (with explicit UI subtotal warnings) to explore the full 18-venue preview. |
| `experience_preference` | `string \| null` | Optional (`null`) | Optional mood/experience vibe (e.g. `"Calm and peaceful"`), scored against stored venue traits without inventing attributes. |
| `departure_time` | `string` | Optional (`"now"`) | `"now"` (uses current `Asia/Kolkata` time) or ISO-8601 datetime string. Used for `expected_arrival_at_ist` and published opening-hours compatibility. |
| `planned_stay_minutes` | `int \| null` | Optional (`null`) | User-supplied stay minutes (`1..1440`). Never invented or required. Only when supplied (or selecting a timed offering) is `total_outing_minutes` populated. |
| `planned_return_departure_time` | `string \| null` | Optional (`null`) | Optional ISO-8601 return departure time in `Asia/Kolkata`. Only when supplied (or `planned_stay_minutes` is supplied) is `expected_return_at_ist` populated. |

#### Realistic Request Example (`POST /belagavi-preview-recommendations`)

```json
{
  "location": "Tilakwadi, Belagavi",
  "coordinates": null,
  "available_time_minutes": 120,
  "budget": "300.00",
  "group_size": 2,
  "interests": ["gaming", "ps5"],
  "preferred_categories": ["Adventure & Fun"],
  "surprise_me": false,
  "selected_offering_ids": ["OFF-BGM-GAMEBREW-PS5-ROOM"],
  "facility_filters": {
    "pet_friendly": null,
    "wheelchair_accessible": null,
    "parking_available": null,
    "wifi_available": null,
    "outdoor_seating": null
  },
  "max_distance_km": 15.0,
  "weather_condition": null,
  "include_unknown_prices": true
}
```

---

### E. Actual Observed Response Example (`POST /belagavi-preview-recommendations`)

Captured verbatim from FastAPI `TestClient` using the exact request above (optional offering list trimmed for readability after the first item):

```json
{
  "request_summary": {
    "location": "Tilakwadi, Belagavi",
    "coordinates": null,
    "available_time_minutes": 120,
    "budget": "300.00",
    "group_size": 2,
    "interests": ["gaming", "ps5"],
    "preferred_categories": ["Adventure & Fun"],
    "surprise_me": false,
    "selected_offering_ids": ["OFF-BGM-GAMEBREW-PS5-ROOM"],
    "facility_filters": {
      "pet_friendly": null,
      "wheelchair_accessible": null,
      "parking_available": null,
      "wifi_available": null,
      "outdoor_seating": null
    },
    "max_distance_km": 15.0,
    "weather_condition": null,
    "include_unknown_prices": true
  },
  "weather_context": {
    "available": false,
    "status": "unavailable",
    "condition": null,
    "is_live_data": false,
    "source": "unavailable",
    "note": "Weather data unavailable: WEATHER_API_KEY is not configured."
  },
  "travel_time_data_available": false,
  "surprise_me_applied": false,
  "total_matches": 1,
  "recommendations": [
    {
      "venue": {
        "id": "VEN-BGM-GAMEBREW-TILAKWADI",
        "name": "GAMEBREW (Tilakwadi)",
        "place_type": "multi_experience_venue",
        "discovery_categories": [
          "Adventure & Fun",
          "Food & Cafés",
          "Unique Experiences"
        ],
        "description": "Multi-experience gaming cafe in Tilakwadi, Belagavi offering RTX 5060 gaming PCs, private PS5 rooms, racing simulators, American pool tables, and a separate cafe beverage/snack menu.",
        "location": "Second Floor, Khanapur Main Rd, above KFC, beside Axis Bank, Tilakwadi, Belagavi",
        "location_details": {
          "address": "Second Floor, Khanapur Main Rd, above KFC, beside Axis Bank, Mrutyunajay Nagar, Hindu Nagar, Tilakwadi",
          "locality": "Tilakwadi",
          "taluk": "Belagavi",
          "district": "Belagavi",
          "state": "Karnataka",
          "pincode": "590006"
        },
        "coordinates": null,
        "indoor_outdoor": "indoor",
        "weather_suitability": null,
        "opening_hours": {
          "schedule_text": "Daily: 11:00 AM - 11:00 PM (as published on official website)",
          "verification_status": "verified",
          "sources": [
            {
              "source_name": "GAMEBREW Official Website",
              "source_type": "official_website",
              "source_url": "https://www.gamebrew.cafe/",
              "last_verified_at": "2026-12-10T01:00:00+05:30",
              "notes": "Coordinates excluded because website embed shows only a viewport bbox without an independently verified OSM building node."
            }
          ],
          "last_verified_at": "2026-12-10T01:00:00+05:30"
        },
        "operational_status": {
          "status": "unknown",
          "verification_status": "unknown",
          "reason": null,
          "sources": [],
          "last_verified_at": null
        },
        "entry_charge": {
          "pricing_unit": "unknown",
          "amount": null,
          "currency": "INR",
          "unit_capacity": null,
          "hourly_scope": null,
          "hourly_rounding": "ceil_hour",
          "verification_status": "unknown",
          "price_note": "No standalone venue entry cover is published; gaming rigs are priced separately per hour and cafe items per menu.",
          "sources": [],
          "last_verified_at": null
        },
        "facilities": {
          "pet_friendly": { "available": null, "verification_status": "unknown", "sources": [], "last_verified_at": null },
          "wheelchair_accessible": { "available": null, "verification_status": "unknown", "sources": [], "last_verified_at": null },
          "parking_available": { "available": null, "verification_status": "unknown", "sources": [], "last_verified_at": null },
          "wifi_available": { "available": null, "verification_status": "unknown", "sources": [], "last_verified_at": null },
          "outdoor_seating": { "available": null, "verification_status": "unknown", "sources": [], "last_verified_at": null }
        },
        "supports_standalone_visit": true,
        "estimated_visit_duration_minutes": null,
        "min_group_size": 1,
        "max_group_size": null,
        "interest_tags": ["gaming", "esports", "sim_racing", "pool", "cafe", "indoor_fun"],
        "is_sample_data": false,
        "verification_status": "verified",
        "data_source": "gamebrew_official_website",
        "sources": [
          {
            "source_name": "GAMEBREW Official Website",
            "source_type": "official_website",
            "source_url": "https://www.gamebrew.cafe/",
            "last_verified_at": "2026-12-10T01:00:00+05:30",
            "notes": null
          }
        ],
        "last_verified_at": "2026-12-10T01:00:00+05:30"
      },
      "recommendation_mode": "venue_with_offering",
      "primary_offering": {
        "offering": {
          "id": "OFF-BGM-GAMEBREW-PS5-ROOM",
          "venue_id": "VEN-BGM-GAMEBREW-TILAKWADI",
          "name": "PS5 Private Room Session",
          "offering_type": "console_gaming",
          "discovery_categories": ["Adventure & Fun"],
          "description": "Private PS5 console gaming room with 4K TV and sofa seating at GAMEBREW Tilakwadi; official website lists Rs 150/hour base room rate plus Rs 50 controller charge where applicable.",
          "interest_tags": ["ps5", "console_gaming", "group_gaming", "gaming"],
          "price_info": {
            "pricing_unit": "per_hour",
            "amount": "150.00",
            "currency": "INR",
            "unit_capacity": null,
            "hourly_scope": "per_group",
            "hourly_rounding": "ceil_hour",
            "verification_status": "verified",
            "price_note": "Base room rate is Rs 150/hour per group; official website also lists an additional Rs 50 controller charge where applicable. Calculated base total does NOT include optional extra controller fees.",
            "sources": [
              {
                "source_name": "GAMEBREW Official Website",
                "source_type": "official_website",
                "source_url": "https://www.gamebrew.cafe/",
                "last_verified_at": "2026-12-10T01:00:00+05:30",
                "notes": "Pricing and equipment details directly extracted from official web bundle."
              }
            ],
            "last_verified_at": "2026-12-10T01:00:00+05:30"
          },
          "estimated_duration_minutes": 60,
          "min_group_size": 1,
          "max_group_size": 20,
          "is_mandatory": false,
          "availability": {
            "status": "unknown",
            "verification_status": "unknown",
            "booking_source": null,
            "sources": [],
            "last_verified_at": null
          },
          "is_sample_data": false,
          "verification_status": "verified",
          "data_source": "gamebrew_official_website",
          "sources": [
            {
              "source_name": "GAMEBREW Official Website",
              "source_type": "official_website",
              "source_url": "https://www.gamebrew.cafe/",
              "last_verified_at": "2026-12-10T01:00:00+05:30",
              "notes": "Pricing and equipment details directly extracted from official web bundle."
            }
          ],
          "last_verified_at": "2026-12-10T01:00:00+05:30"
        },
        "calculated_group_cost": "150.00",
        "calculated_per_person_cost": "75.00",
        "units_required": 1,
        "billable_hours": 1,
        "selection_source": "user_selected",
        "match_score": 85.0,
        "suitability_reasons": ["Matches interests: gaming, ps5."]
      },
      "mandatory_offerings": [],
      "selected_offerings": [
        { "...same evaluated OFF-BGM-GAMEBREW-PS5-ROOM item..." }
      ],
      "optional_offerings": [
        {
          "offering": {
            "id": "OFF-BGM-GAMEBREW-PC-GAMING",
            "name": "PC Gaming Session (RTX 5060 Rigs)",
            "offering_type": "pc_gaming",
            "...": "..."
          },
          "calculated_group_cost": "180.00",
          "calculated_per_person_cost": "90.00",
          "units_required": 2,
          "billable_hours": 1,
          "selection_source": "optional",
          "match_score": 55.0,
          "suitability_reasons": ["Matches interests: gaming."]
        }
      ],
      "cost_breakdown": {
        "currency": "INR",
        "entry_charge_applied_once": true,
        "venue_entry_group_cost": null,
        "venue_entry_per_person_cost": null,
        "mandatory_offerings_group_cost": "0.00",
        "selected_offerings_group_cost": "150.00",
        "total_group_cost": "150.00",
        "total_per_person_cost": "75.00",
        "included_offering_ids": ["OFF-BGM-GAMEBREW-PS5-ROOM"],
        "has_unknown_price_component": true,
        "venue_entry_price_known": false,
        "budget_fit_status": "conditional_partial_known_only",
        "is_final_total_confirmed": false,
        "pricing_notes": [
          "Venue entry price is unknown (not treated as free); unknown entry charges are excluded from the known-cost subtotal and may increase the final cost.",
          "Numeric totals reflect known-cost subtotals only; unknown price component(s) may increase the final cost."
        ]
      },
      "match_score": 62.0,
      "total_selected_duration_minutes": 60,
      "distance_km": null,
      "distance_type": "unavailable",
      "outbound_distance_km": null,
      "return_distance_km": null,
      "outbound_travel_minutes": null,
      "return_travel_minutes": null,
      "route_provider": null,
      "travel_mode": null,
      "travel_time_is_estimate": false,
      "travel_time_status": "unavailable",
      "time_fit_status": "conditional_activity_only",
      "estimated_round_trip_travel_minutes": null,
      "total_outing_minutes": null,
      "weather_data_status": "unavailable",
      "opening_hours_verified_live": false,
      "interest_match_type": "direct_match",
      "related_match_reason": null,
      "data_confidence_score": 48.0,
      "data_confidence_level": "medium",
      "verified_facts": ["Verified opening hours", "Visit/offering duration known"],
      "unknown_or_unverified_facts": ["Coordinates missing or unverified", "Some entry or offering prices unknown"],
      "score_breakdown": {
        "interests": 30.0,
        "category": 5.0,
        "budget_fit": 4.0,
        "time_fit": 8.0,
        "opening_hours": 10.0,
        "distance_weather": 0.0,
        "facilities": 0.0
      },
      "suitability_reasons": [
        "Direct interest match (30.0/30): gaming, ps5.",
        "Matches selected discovery category (5.0/5).",
        "Conditional budget fit (4.0/15): known-cost subtotal fits budget, but unknown price component(s) may increase total cost.",
        "Conditional time fit (8.0/15; round-trip road travel estimate unavailable).",
        "Geographic distance could not be verified and max_distance_km radius filtering could not be performed without verified origin coordinates (no distance points awarded); road travel ETA estimates are unavailable.",
        "Venue weather suitability is unknown (0.0/5 weather points; not treated as weather-suitable).",
        "Estimated arrival falls within published hours (10.0/10).",
        "No specific facility filters requested (0.0/5).",
        "Sourced opening hours (Daily: 11:00 AM - 11:00 PM (as published on official website)) are verified from cited provenance; real-time open/closed status is not verified.",
        "Current operational status is unknown; whether the venue is open now has not been confirmed."
      ]
    }
  ],
  "message": "Real-world Belagavi preview (not a production-confirmed itinerary). Found 1 conditional real-world venue match(es) for 'Tilakwadi, Belagavi'. Visit/offering durations fit your available time, but bidirectional travel time is unverified. Radius filtering (max_distance_km=15.0 km) could not be performed because verified origin coordinates were not supplied.",
  "contains_sample_data": false
}
```

### F. HTTP Status Behavior & Loading / Error / Empty States

| HTTP Status | Meaning | Response Body Shape | Required Frontend Handling |
| :--- | :--- | :--- | :--- |
| **`200 OK`** | Request succeeded (`total_matches >= 0`). | `VenueRecommendationResponse` | Check `total_matches === 0` cleanly; render `response.message` (includes preview disclaimer and exclusion summary). |
| **`422 Unprocessable Entity`** | Pydantic validation failed **OR** `selected_offering_ids` contains an unknown ID. | Either FastAPI array `detail: [{ loc, msg, type }]` OR string `detail: "Unknown selected_offering_ids: ..."` | Handle **both** `typeof detail === "string"` and `Array.isArray(detail)` (`loc.join("."): msg`). Display inline validation banner; keep previous form values. |
| **`500 Internal Server Error`** | Curated dataset failed validation/loading or unexpectedly contained sample records in Belagavi preview (`route` fails safely without sample fallback). | `{ "detail": "Real-world Belagavi preview dataset failed validation or loading: ..." }` | Show non-fatal error state with retry option. Never fall back silently to `/venue-recommendations` sample data when `/belagavi-preview-recommendations` errors. |
| **`503 Service Unavailable`** | Curated real-world Belagavi dataset is empty (`sample fallback is disabled`). | `{ "detail": "Real-world Belagavi preview dataset is empty; sample fallback is disabled." }` | Show service-unavailable notice without mocking data. |

- **Loading & Empty Results (`200` with `total_matches: 0`):** Disable duplicate submit during fetch, preserve active filters, display `response.message` verbatim (it already explains active exclusions such as `"excluded venue(s) with unknown weather suitability under active weather check"` or `"excluded venue(s) with unknown entry prices (include_unknown_prices=False)"`), and offer quick actions (e.g., toggle `include_unknown_prices`, clear weather/facility filters, or widen `max_distance_km`).

---

## 2. Data Display Specification

Every rule below maps directly to backend fields so the UI never misleads users:

| Concept | Exact Fields to Inspect | Required Frontend Display Behavior |
| :--- | :--- | :--- |
| **Experimental Real-World Banner** | `response.contains_sample_data === false` (on preview route) vs `true` (on sample route) | Always display a prominent banner on `/belagavi-preview-recommendations`: **"Experimental Real-World Belagavi Preview — Not a live-confirmed itinerary"**. If using `/venue-recommendations`, label **"Sample / Demo Data Only"**. |
| **Venue Identity & Source Links** | `venue.name`, `venue.place_type`, `venue.location`, `venue.location_details`, `venue.sources[]`, `venue.coordinates.sources[]` | Show venue name, formatted `place_type`, district/locality address, and render clickable `target="_blank" rel="noopener noreferrer"` citations for `venue.sources` (and `offering.sources` where present). |
| **Venue Entry Fees** | `cost_breakdown.venue_entry_price_known`, `cost_breakdown.venue_entry_group_cost`, `cost_breakdown.venue_entry_per_person_cost`, `venue.entry_charge.pricing_unit` | When `venue_entry_price_known === false` (or `null` entry costs): show **"Entry price unavailable"**. When `entry_charge.pricing_unit === "free"` (`0.00`): show **"Free Entry (₹0.00)"** — **do not** claim ancillary expenses (parking/guides) are free (**see Gokak Falls note below**). |
| **Mandatory & Selected Offerings** | `rec.mandatory_offerings[]`, `rec.selected_offerings[]`, `rec.primary_offering` | Show mandatory items under **"Mandatory (Included)"** and user-selected / default primary offering under **"Selected (Included)"**. **Always display `item.offering.price_info.price_note`** next to each offering so published caveats like PS5 **`+ ₹50 controller` exclusion** and `₹120/30-min` alternatives are never hidden (`CostBreakdown.pricing_notes` does not copy `offering.price_info.price_note`). Render `primary_offering` without duplicating it if already inside `mandatory_offerings` or `selected_offerings`. |
| **Optional Offerings** | `rec.optional_offerings[]`, `rec.recommendation_mode` | Render under **"Optional Add-ons (Not in Total)"**. Clicking an optional offering should add its `offering.id` to `selected_offering_ids` and re-query the backend. Always render `optional_offerings` even when `recommendation_mode === "venue_only"` (**see GAMEBREW note below**). |
| **Per-Person & Group Costs** | `cost_breakdown.total_group_cost`, `cost_breakdown.total_per_person_cost`, `cost_breakdown.budget_fit_status`, `cost_breakdown.is_final_total_confirmed`, `cost_breakdown.pricing_notes[]` | Use backend Decimal strings directly. Display both group cost and per-person cost clearly labelled with currency (`INR`). |
| **Unknown Prices & Partial Known Subtotals** | `cost_breakdown.has_unknown_price_component`, `cost_breakdown.is_final_total_confirmed`, `cost_breakdown.budget_fit_status === "conditional_partial_known_only"` | Never display `₹0.00` as the full visit price when unknown components exist! If `has_unknown_price_component === true` and `total_group_cost === "0.00"`, show **"Known costs currently ₹0 — Final cost unavailable (some prices unknown)"**. If `> 0`, label **"Known-Cost Subtotal Only (Final total unconfirmed)"** and render `cost_breakdown.pricing_notes`. |
| **Opening Hours & Operational Status** | `venue.opening_hours.schedule_text`, `rec.published_hours_status`, `rec.published_hours_warning`, `rec.published_hours_note`, `venue.operational_status.status`, `rec.opening_hours_verified_live` | When `schedule_text === null`: display **"Opening hours unknown"**. When `schedule_text` exists: show schedule alongside `published_hours_status`. Display `published_hours_warning` prominently (e.g. **`"Published opening hours indicate estimated arrival is after closing time."`**) without claiming live closure; `opening_hours_verified_live` remains `false`. |
| **Straight-Line vs Road Distance** | `rec.distance_km`, `rec.distance_type` (`"straight_line_haversine" \| "road_routing" \| "unavailable"`), `rec.approximate_proximity_km`, `rec.outbound_distance_km`, `rec.return_distance_km`, `rec.total_round_trip_distance_km`, `rec.route_provider`, `rec.travel_mode` | When configured ORS routing fails, `distance_type === "unavailable"` and `distance_km === null` (never disguised as road distance); optional `approximate_proximity_km` is strictly straight-line proximity. Only label road distance when `distance_type === "road_routing"` (showing outbound, return, and `total_round_trip_distance_km`). |
| **Travel Time & Remaining Exploration Time** | `rec.total_selected_duration_minutes`, `rec.outbound_travel_minutes`, `rec.return_travel_minutes`, `rec.estimated_round_trip_travel_minutes`, `rec.remaining_available_time_minutes`, `rec.total_outing_minutes`, `rec.departure_time_ist`, `rec.expected_arrival_at_ist`, `rec.expected_return_at_ist`, `rec.travel_time_status`, `rec.time_fit_status`, `rec.travel_time_is_estimate` | When `travel_time_status === "route_estimates_available"`: show outbound, return, round-trip travel estimate (`route estimate, not live traffic`), `expected_arrival_at_ist`, and **`remaining_available_time_minutes`** labelled *"available for your own exploration (not a fixed stay)"* — keeping `total_outing_minutes === null` unless user supplied `planned_stay_minutes` or selected a timed offering. On `"partial_only"`, show only the succeeded leg and mark round-trip/remaining time unavailable. |
| **Interest Matching, Data Confidence & Exclusions** | `rec.interest_match_type` (`"direct_match" \| "related_match" \| "general_fallback" \| "no_preferences_neutral"`), `rec.matched_interests`, `rec.related_match_reason`, `rec.data_confidence_level`, `rec.data_confidence_score`, `response.excluded_interest_matches[]` | Distinguish `"Direct Match"`, `"Related Match"` (e.g. scenic reservoirs/wildlife under `"waterfall"`), and `"General Fallback"` cleanly; show separate `data_confidence_level` (`high` / `medium` / `low` + percentage) so incomplete provenance is never hidden; render `excluded_interest_matches` (e.g., Gokak & Godachinmalki Falls outside `max_distance_km`). |
| **Weather Suitability** | `response.weather_context`, `rec.weather_data_status`, `venue.weather_suitability` | Show `weather_context.note`. Currently **all 18** Belagavi venues have `weather_suitability: null`; show **"Weather suitability unknown"** (`weather_data_status: "unavailable"`). Explain to users that selecting a concrete weather condition excludes venues with unknown weather suitability. |
| **Facility Filters & Tri-State Display** | `venue.facilities.<name>` (`available`: `true \| false \| null`, `verification_status`) | Controls must allow **3 states (`Any / Yes / No` → `null / true / false`)**. On venue cards, render `true` as `"Verified Available"`, `false` as `"Not Available"`, and `null` as `"Unknown"`. Never turn `null` into `"No"` or `"Yes"`. |
| **Offering Availability** | `offering.availability.status` (`"unknown"` in Belagavi preview), `offering.availability.verification_status` | Display **"Availability unverified (booking check not connected)"**. Never render green `"Available / Bookable Now"` badges when status is `"unknown"`. |

### Special Display Cases Verified in Belagavi Preview

1. **Gokak Falls (`VEN-BGM-GOKAK-FALLS`) — Free Entry vs Unknown Parking/Incidental Costs:**
   - Gokak Falls has verified `entry_charge.pricing_unit = "free"`, so the backend sets `cost_breakdown.budget_fit_status = "confirmed_within_budget"`, `is_final_total_confirmed = true`, and `total_group_cost = "0.00"`.
   - However, its `facilities.parking_available.available` is `null` (`verification_status: "unknown"`).
   - **Required UI handling:** Label `VEN-BGM-GOKAK-FALLS` as **"Free Entry (₹0.00)"** and qualify `is_final_total_confirmed` cleanly (e.g., **"Entry + selected offerings confirmed; parking/transport/incidental costs not included"**) rather than promising a zero-spend trip.

2. **GAMEBREW (`VEN-BGM-GAMEBREW-TILAKWADI`) — Multi-Experience Optional Offerings & Price Caveats:**
   - GAMEBREW has `supports_standalone_visit: true` (visitors can use its café lounge without mandatory gaming packages) and 4 optional hourly gaming offerings (`PC Gaming`, `PS5 Private Room`, `Sim Racing`, `American Pool Table`).
   - If the user filters by `Adventure & Fun` **without** passing `selected_offering_ids`, the backend returns GAMEBREW in `recommendation_mode: "venue_only"`, with `primary_offering: null` and all 4 paid sessions inside `optional_offerings`.
   - **Required UI handling:** Render `optional_offerings` interactively even in `venue_only` mode so the user can toggle/select e.g. `OFF-BGM-GAMEBREW-PC-GAMING` or `OFF-BGM-GAMEBREW-PS5-ROOM` and resubmit with `selected_offering_ids` to get exact hourly group/per-person totals + always display `offering.price_info.price_note` (`+ Rs 50` controller caveat / `Rs 120` 30-min options).

---

## 3. Feature Boundaries

- **`POST /belagavi-preview-recommendations`:** Isolated experimental real-world Belagavi preview backed exclusively by `load_real_world_venues_and_offerings()` (**18 venues**, **4 offerings**, `is_sample_data: false`). Fails safely (`500`/`503`) on invalid/empty data; never falls back to sample records.
- **`POST /venue-recommendations`:** Sample/demo endpoint backed exclusively by `sample_venues_offerings.json` + `legacy_adapter.py` (**15 venues**, **14 offerings**, `is_sample_data: true`). Keep separated from Belagavi preview; never mix IDs across endpoints.
- **No Production-Confirmed Live Itinerary Claims:** Road routing can be enabled server-side via `OPENROUTESERVICE_API_KEY` (`OpenRouteServiceProvider`, Directions v2 `driving-car`), which provides **estimated** road distance and travel duration (not live traffic). Live Weather API, live open/closed status clocks, and real-time slot reservation are not connected. All itinerary results are **deterministic, rule-based context matches** (`weight sum = 100.0`, no ML predictions in Feature 1).
- **Feature 2 (Tourist Crowd Predictor):** Completely separate component owned outside this Feature 1 integration; do **not** display Feature 1 operational/availability statuses as crowd predictions.

---

## 4. Practical Integration Checklist for the React Developer

- [ ] **API Client Setup:** Configure `VITE_API_BASE_URL` (default `http://127.0.0.1:8000`) and verify connectivity with `GET /health`. Use `POST /belagavi-preview-recommendations` for the Belagavi experimental view and never mix IDs with `POST /venue-recommendations`.
- [ ] **Request Payload Construction:**
  - Validate `location` (>= 2 chars), `available_time_minutes` (`1–1440`), `budget >= 0`, `group_size` (`1–50`), `max_distance_km` (`> 0, <= 200`).
  - Omit or send `coordinates: null` unless real latitude/longitude are known; only set `is_verified: true` when coordinates actually came from GPS/map pin.
  - Send `preferred_categories: []` when `surprise_me: true` (or keep checkboxes disabled while Surprise Me is active).
  - Send tri-state facility filters (`null` for Any, `true` for Required, `false` for Excluded).
  - Expose an intentional `include_unknown_prices` toggle (`true` recommended for exploring the 18-venue Belagavi preview, with subtotal disclaimers).
- [ ] **Response Parsing:** Parse `venue`, `recommendation_mode`, `primary_offering`, `mandatory_offerings`, `selected_offerings`, `optional_offerings`, `cost_breakdown`, `distance_*`, `outbound_distance_km`, `return_distance_km`, `outbound_travel_minutes`, `return_travel_minutes`, `route_provider`, `travel_mode`, `travel_time_is_estimate`, `travel_time_status`, `time_fit_status`, `opening_hours_verified_live`, `interest_match_type`, `related_match_reason`, `data_confidence_score`, `data_confidence_level`, `verified_facts`, `unknown_or_unverified_facts`, `score_breakdown`, `suitability_reasons`, and `message`.
- [ ] **Error Handling:** Parse both string `detail` and Pydantic array `detail` (`loc` + `msg`) cleanly on `422`, and handle `500`/`503` without falling back to sample data.
- [ ] **Conditional Rendering:** Render safe fallbacks whenever nullable fields (`coordinates`, `distance_km`, `total_selected_duration_minutes`, `venue_entry_group_cost`, `opening_hours.schedule_text`, `weather_suitability`, `facility.available`) are `null`. Never render `"nullm"`, `"Open now"`, or `"Free"` for `null`/`unknown`.
- [ ] **No Client-Side Price Recalculation:** Always display backend-calculated `cost_breakdown.*` and offering `calculated_group_cost` / `calculated_per_person_cost` values directly. To preview selecting an optional offering, send its ID in `selected_offering_ids` to the backend rather than adding prices in JS (pricing includes unrounded Decimal comparisons, group/table ceiling divisions, and `ceil_hour` rules).
- [ ] **Source Links & Caveats:** Render `venue.sources`, `venue.coordinates.sources` (if mapped), `offering.sources`, and `offering.price_info.price_note` cleanly with external link attributes.
- [ ] **Mobile Responsiveness:** Stack context filter controls cleanly on narrow viewports (`< 640px`), keep badge groups wrap-friendly (`flex-wrap`), and place cost totals / offering actions cleanly at card top or collapsible drawers.
- [ ] **Local End-to-End Smoke Test:** Run `uvicorn main:app --reload --host 127.0.0.1 --port 8000`, confirm `GET /health` returns `200`, verify `POST /belagavi-preview-recommendations` across `include_unknown_prices=false` (returns `VEN-BGM-GOKAK-FALLS`), `include_unknown_prices=true` (returns 18 venues), `selected_offering_ids: ["OFF-BGM-GAMEBREW-PS5-ROOM"]` (`₹150.00` base + PS5 controller note), `parking_available: true` (returns the 3 verified cafés), and `422` validation errors.

---

## 5. Assessment of Existing Temporary Testing UI (`frontend-test/`)

Based on direct inspection of [App.jsx](file:///Users/khushi/WANDER-AI/frontend-test/src/App.jsx), [App.css](file:///Users/khushi/WANDER-AI/frontend-test/src/App.css), and [index.css](file:///Users/khushi/WANDER-AI/frontend-test/src/index.css):

### What Already Works Well
- Reliable `GET /health` status polling + error display.
- Accurate `VenueRecommendationRequest` payload builder (`parseCommaList`, `validateVenueForm`, tri-state facility filters, verified coordinate toggle).
- Complete separation between `Venue Entry Fee`, `Mandatory Offerings`, `Selected Offerings`, and `Optional Offerings`, plus `formatApiError()` handling both string and Pydantic array `422` errors.
- Honest Stage 8D pricing guards (`formatEntryPrice`, `formatVisitTotalSummary`, `formatDistanceType`) ensuring unknown subtotal `0` never renders as `"Free"`.

### What Is Only a Temporary Testing Interface
- Monolithic single-component structure (`1,458` lines in `App.jsx`) exposing three developer tabs (`/venue-recommendations`, `/recommendations`, `/activities`) with hardcoded `Sample Central Zone` defaults and `SAMPLE_OFFERING_IDS` chips.
- Still wired exclusively to sample endpoints (`/venue-recommendations`, `/recommendations`, `/activities`) — not wired to `/belagavi-preview-recommendations`.
- Displays raw debug metadata (`op: unknown (unknown)`, internal IDs, manual latitude/longitude inputs).

### What to Reuse Conceptually
- `formatApiError()` error-unpacking logic.
- Tri-state filter (`null / true / false`) pattern and server-authoritative `Decimal` cost rendering.
- `formatEntryPrice`, `formatVisitTotalSummary`, and `formatDistanceType` honesty distinctions (`unknown` vs `free`, straight-line vs road distance, conditional vs confirmed outing).

### What NOT to Copy Blindly Into the Final Frontend
1. **Do NOT hit `/venue-recommendations` or use `SAMPLE_OFFERING_IDS`** for real-world Belagavi discovery; call `POST /belagavi-preview-recommendations`.
2. **Guard `total_selected_duration_minutes === null` carefully:** Standalone Belagavi venues have `total_selected_duration_minutes: null`; always render an explicit fallback such as `"Visit duration unknown"` (note: `frontend-test/src/App.jsx` was updated in Stage 11 / ORS to guard `null` durations and render `route_provider`, `travel_mode`, and separate `outbound_travel_minutes` / `return_travel_minutes` route estimates cleanly).
3. **Do NOT copy `OfferingListSection` without adding `item.offering.price_info.price_note`:** `frontend-test` omits `price_note`, which would hide the PS5 `+ ₹50 controller` exclusion note and `₹120/30-min` options.
4. **Do NOT copy the single-facility card line (`App.jsx` line `1044`)**: `frontend-test` only renders `pet_friendly` in the card summary grid; render all relevant facility badges (`parking_available`, `wifi_available`, `outdoor_seating`, `wheelchair_accessible`, `pet_friendly`) from `venue.facilities`.
5. **Add interactive selection for `optional_offerings` & source links (`venue.sources`):** `frontend-test` displays `optional_offerings` read-only and does not render `venue.sources` URLs — both should be interactive/visible in the final UI.
