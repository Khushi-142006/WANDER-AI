# WANDER-AI — Stage 11: Judge Demo Readiness Report

**Feature:** Feature 1 — `"What Can I Do Right Now?" – Real-Time Context Engine`  
**Audit & Hardening Date:** 2026-12-15 (`+05:30`)  
**Repository:** `/Users/khushi/WANDER-AI`

---

## Executive Verdicts (Evidence-Based)

| Area | Verdict | Evidence |
|---|---|---|
| **Input correctness** | **PASS** | Verified React form state, HTML inputs, JSON payloads, Pydantic schemas, and inline safeguards: Location maps strictly to `location`, Available Time maps cleanly to `available_time_minutes` with hour-to-minute hints & presets (`60m/120m/180m/240m`), activity-in-location warning fires cleanly without mutating state, and validation errors clear stale results. |
| **Backend correctness** | **PASS** | `99/99` pytest tests pass (`0` failed, `0` skipped, `1` upstream deprecation warning). Deterministic rule-based engine, strict provenance checks, and HTTP `200`/`422`/`500`/`503` responses all verified. |
| **Real-world data integration** | **PASS (Experimental Preview)** | `POST /belagavi-preview-recommendations` is wired cleanly to the primary tab in `frontend-test/` (`18` Belagavi venues, `4` verified offerings, `0` sample leakage) and fails safely without falling back to sample data. Out-of-scope cities (`Bengaluru`, `Waterfalls`, `Mumbai`) now return `0` matches with explicit Belagavi-scope explanation. |
| **Pricing correctness** | **PASS** | Exact unrounded `Decimal` budget math across all 7 `PricingUnit` types; unknown prices stay `null`/`conditional_partial_known_only`; Gokak Falls displays `"Free Entry (₹0.00) — parking & incidental costs unknown"`; GAMEBREW exposes optional offerings interactively and visibly displays PS5 `+ Rs 50 controller` and `Rs 120/30min` notes without hidden billing. |
| **Time and distance correctness** | **PASS** | User available time, unknown visit duration (`total_selected_duration_minutes === null`), conditional time fit, straight-line Haversine distance, road distance, and unverified round-trip travel are never confused; zero `"nullm"` or `"1 minute"` fake defaults. |
| **Frontend functionality** | **PASS (Updated Test UI)** | `vite build` succeeds in `268ms` (`30` modules); `0` console errors across `46+` browser steps; `0px` horizontal overflow verified at `375x812` mobile width across both Belagavi Preview and Sample tabs. Note: final production frontend remains owned separately outside this repo. |
| **End-to-end functionality** | **PASS** | Full Browser -> Vite -> FastAPI -> Dataset -> Response -> Rendered UI loop verified in Chromium for both **Belagavi Preview (`POST /belagavi-preview-recommendations`)** and **Sample Venues (`POST /venue-recommendations`)** flows. |
| **Judge demonstration readiness** | **PASS (Ready for Feature 1 Experimental Preview Demo)** | Clean, reliable, honest demo flow highlighting real Belagavi data + strict handling of unknowns. Clearly note during demo that live external Weather/Maps/Operational/Booking APIs are disconnected and Feature 2 (Crowd Predictor) is a separate module. |

---

## 1. Original Issues Found & 2. Root Causes

1. **Reported Issue — Entering `"Waterfalls"` in the first field & unexpected `1 minute` behavior (`Task 1`):**
   - **Code trace:** `vLocation` (`frontend-test/src/App.jsx`) maps strictly to `request.location` (`string`), while `vAvailableTime` (`type="number" min="1" max="1440"`) maps strictly to `request.available_time_minutes`. There was no code assignment overwriting `available_time_minutes = 1` from `location`.
   - **True UX root causes:**
     - Field #1 was simply labelled `"Location"` (`placeholder="e.g. Sample Central Zone"`) immediately beside a raw `"Available Time (minutes)"` numeric input with `min="1"` and no duration presets or hours conversion. Testers entering `"Waterfalls"` into Field #1 sent `"location": "Waterfalls"` (ignoring waterfalls as an interest), and testers entering `"1"` or `"3"` thinking of **hours** sent `available_time_minutes: 1` (**1 minute**)!
     - Additionally, when connected to Belagavi standalone venues (`estimated_visit_duration_minutes: null`), `App.jsx` originally formatted `Conditional: ${rec.total_selected_duration_minutes}m`, printing **`"nullm"`**.
2. **Real-World Belagavi Endpoint Was Not Integrated Into `frontend-test/` (`Task 2`):**
   - `frontend-test/` only queried sample endpoints (`/venue-recommendations`, `/recommendations`, `/activities`), returning fictional `"Sample ..."` venues even when searching `"Belagavi"`.
3. **Out-of-Scope Cities Returned All 18 Belagavi Venues (`Task 3 Scenario 8` & `Task 6`):**
   - Sending `"location": "Bengaluru"` or `"Waterfalls"` without GPS coordinates to `POST /belagavi-preview-recommendations` previously returned all `18` Belagavi matches labelled `"Found 18 conditional real-world venue match(es) for 'Bengaluru'"`.
4. **Pricing Caveats, Facilities, Sources & Stale Errors (`Tasks 5 & 7`):**
   - `frontend-test/` did not display `offering.price_info.price_note` (hiding GAMEBREW PS5 `+ Rs 50 controller` & `₹120/30-min` caveats), did not qualify Gokak Falls `Free` entry with unknown parking status, showed only `pet_friendly` on cards, omitted `venue.sources` links, left old result cards visible below `Validation Error` banners, and used fixed `minmax(360px, 1fr)` grid widths.

---

## 3. Exact Files Modified

1. [belagavi_preview.py](file:///Users/khushi/WANDER-AI/backend/routes/belagavi_preview.py)
   - Added `_extract_belagavi_scope_terms()` and `_is_belagavi_scope_location()` so `POST /belagavi-preview-recommendations` verifies `selected_offering_ids` (`422`), checks Belagavi district/locality scope when verified origin coordinates are absent, and returns `0` matches with an explicit scope explanation instead of forcing Belagavi venues onto out-of-scope locations (`Bengaluru`, `Waterfalls`, `Mumbai`).
2. [test_belagavi_preview.py](file:///Users/khushi/WANDER-AI/backend/tests/test_belagavi_preview.py)
   - Added `test_belagavi_preview_out_of_scope_location_returns_zero_without_forcing_results` verifying HTTP `200`, `total_matches == 0` for `"Bengaluru"`, `"Waterfalls"`, `"Mumbai"`, preserved matches for `"Tilakwadi"`, and `422` for invalid `selected_offering_ids`.
3. [App.jsx](file:///Users/khushi/WANDER-AI/frontend-test/src/App.jsx)
   - Added first-class **`Belagavi Preview (Real-World · Experimental)`** tab (`POST /belagavi-preview-recommendations`) strictly separate from **`Sample Venues (Demo)`** (`POST /venue-recommendations`) and legacy tabs, with non-fallback error handling.
   - Renamed Field #1 to **`Starting Location (Area / City)`** with Belagavi guidance, activity-in-location warning, duration presets (`1h/2h/3h/4h`), live hours/minutes readout, and `< 15 min` hours-vs-minutes warning.
   - Replaced `"nullm"` with explicit unknown-duration copy; rendered all 5 tri-state facility indicators, clickable `Verified Sources` links, Gokak Falls unknown-parking qualification, interactive `+ Select & Price` offering selection, visible `offering.price_info.price_note` caveats, zero-interest-overlap notice, and clearing of stale results on validation/API errors.
4. [App.css](file:///Users/khushi/WANDER-AI/frontend-test/src/App.css)
   - Added `.preview-banner`, `.sample-banner`, `.field-hint-warn`, `.offering-actions`, `.offering-note`, `.source-link`, `.summary-toggle`, responsive `min-width: 0` grid rules, `overflow-wrap: anywhere` wrapping, and `minmax(min(100%, 340px), 1fr)` card grids for zero mobile horizontal overflow.
5. [STAGE_11_JUDGE_READINESS_REPORT.md](file:///Users/khushi/WANDER-AI/docs/STAGE_11_JUDGE_READINESS_REPORT.md) *(this report)*.

---

## 4. Input Mapping Verification (`Task 1`)

- `Starting Location (Area / City)` (`name="location"`) -> `payload.location` (`string`, trimmed)
- `Available Time (minutes)` (`name="available_time_minutes"`) -> `payload.available_time_minutes` (`number`, `1..1440`)
- `Budget per Person (INR)` (`name="budget"`) -> `payload.budget` (`string` Decimal, `>= 0`)
- `Group Size (people)` (`name="group_size"`) -> `payload.group_size` (`number`, `1..50`)
- `Max Radius (km)` (`name="max_distance_km"`) -> `payload.max_distance_km` (`float`, `0.1..200`)
- `Activities / Interests` (`name="interests"`) -> `payload.interests` (`list[str]`, lowercased)
- `Preferred Categories` -> `payload.preferred_categories` (`[]` when `surprise_me=true`)
- `Facility Filters` -> `payload.facility_filters` (`null | true | false`)
- Empty location (`""`) clears previous cards and triggers `Validation Error: Starting location must contain at least 2 characters.`; typing `"Waterfalls"` triggers a non-blocking helper hint, preserves `available_time_minutes`, and safely yields `0` results on Belagavi Preview with out-of-scope explanation.

---

## 5. Scenario-by-Scenario API Results (`POST /belagavi-preview-recommendations`, Verified via `TestClient`)

| # | Scenario Payload | HTTP | Matches | Returned Venues | Match / Exclusion Reason | Budget Fit | Time Fit | Distance | Key Unknowns Kept Honest |
|---|---|---|---|---|---|---|---|---|---|
| **1** | `Belagavi` + `interests=["waterfall"]` + `180m` + `₹500` (`include_unknown=true`) | `200` | `18` | Gokak Falls (`54.5`), Godachinmalki Falls (`46.5`), plus 16 other Belagavi venues (`16.5`) ranked lower | Interests rank matching waterfalls at the top without excluding other Belagavi options; all pass time/budget (`include_unknown=true`) | Gokak: `confirmed_within_budget`; others: `conditional_partial_known_only` | `conditional_activity_only` | `unavailable` (no origin coords) | Visit duration, weather, operational status, 17 entry fees |
| **2** | `Belagavi` + `["Nature & Tourist Places"]` + `120m` + `₹300` (`include_unknown=true`) | `200` | `11` | Gokak Falls, Belagavi Fort, Bhimgad WLS, Godachinmalki Falls, Kamala Basadi, Kapileshwara Temple, Kittur Fort, Navilutirtha Dam, Rajhansgad Fort, Rakkaskop Reservoir, Yellamma Temple | Filtered to `Nature & Tourist Places`; 7 café/gaming venues excluded by category | Gokak confirmed; 10 conditional | `conditional_activity_only` | `unavailable` | Duration, weather, travel time, 10 entry prices |
| **3** | `Belagavi` + `["Food & Cafés"]` + `120m` + `₹500` (`include_unknown=true`) | `200` | `7` | CCD Sadashiva Nagar, Fort Caffe Cibus, GAMEBREW, Kava, Kiosk Kaffee, Mélange, Niyaaz Khade Bazar | Filtered cleanly to the 7 curated Belagavi food/café venues | `conditional_partial_known_only` | `conditional_activity_only` | `unavailable` | Entry/cover charge (menu-based), duration, live status |
| **4** | `Belagavi` + `["Adventure & Fun"]` + `180m` + `₹500` (`include_unknown=true`) | `200` | `1` (base) / `1` (`PS5 Room` selected) | GAMEBREW (Tilakwadi) | Only active verified Adventure & Fun venue in Belagavi dataset; returns `venue_only` + 4 optional offerings, or `venue_with_offering` (`₹150` group) when PS5 selected | `conditional_partial_known_only` (entry unknown) | `conditional_activity_only` (60m activity fits when offering selected) | `unavailable` | Cover fee, `+ ₹50 controller` extra caveat shown, booking slot availability |
| **5** | `Belagavi` + `group_size=4` + `180m` + `₹1000` pp (`include_unknown=true`) | `200` | `18` | All 18 Belagavi venues | All 18 allow `group_size=4` (`min=1`, `max=None`); all fit known costs `<= ₹1000` pp | Gokak confirmed; 17 conditional | `conditional_activity_only` | `unavailable` | Same unverified travel/hours/duration/entry unknowns |
| **6** | `Belagavi` + `include_unknown_prices=true` | `200` | `18` | All 18 Belagavi venues | Unknown-price venues included conditionally with subtotal caveats | Gokak confirmed; 17 conditional | `conditional_activity_only` | `unavailable` | `17/18` entry prices preserved as `null` |
| **7** | `Belagavi` + `include_unknown_prices=false` | `200` | `1` | Gokak Falls only | Route reports `Filtered out: excluded venue(s) with unknown entry prices (include_unknown_prices=False)` | `confirmed_within_budget` (`0.00` entry) | `conditional_activity_only` | `unavailable` | Parking/incidental status unknown, duration/weather/travel unknown |
| **8** | `location="Bengaluru"` + `180m` + `₹500` (`include_unknown=true`) | `200` | `0` | `[]` | Stopped before matching Belagavi data; explains curated scope covers Belagavi district only and matching verified data for `'Bengaluru'` is not currently available | N/A | N/A | N/A | Honest scope boundary |
| **9** | `Belagavi` + `interests=["scuba diving"]` + `180m` + `₹500` | `200` | `18` | All 18 venues (`interest_pts=0.0`; Gokak `24.5`, others `16.5`) | Interests affect ranking (`0/30` pts, `"No direct interest tag overlap"`), UI shows explicit no-interest-match banner | Gokak confirmed; 17 conditional | `conditional_activity_only` | `unavailable` | Zero interest overlap surfaced clearly |
| **10** | `Belagavi` + unverified coords (`is_verified=false`, `max_distance_km=10.0`) | `200` | `18` | All 18 venues | Unverified origin coords trigger conditional no-radius fallback; message explicitly states `Radius filtering (max_distance_km=10.0 km) could not be performed because verified origin coordinates were not supplied.` | Gokak confirmed; 17 conditional | `conditional_activity_only` | `unavailable` | Distance unverified (`0.0` distance points) |

---

## 6. Pricing & 7. Dataset Verification

- **Current Real-World Belagavi Dataset (`load_real_world_venues_and_offerings()`):** **18 venues**, **4 offerings**, `is_sample_data=False`, zero `sample_demo` sources. Deferred candidates (`CVPI Khanapur`, `Bhimgad Adventure Camp` & `Nature Walk`) remain excluded from active recommendations.
- **Combined Sample Dataset:** Remains **15 venues**, **14 offerings** (`6` native + `9` legacy adapted; `9` original legacy activities preserved).
- **Pricing Display Verified:**
  - `Gokak Falls` renders `"Free Entry (₹0.00) — parking & incidental costs unknown"` and `"Entry + Offerings Total (Ancillary Unknown)"`.
  - `Godachinmalki Falls` & unknown-entry venues show `"Entry price unavailable"` and `"Known costs currently ₹0 (subtotal only) — Final cost unavailable — some prices are unknown."`.
  - `GAMEBREW (Tilakwadi)` shows all 4 offerings with accurate units (`₹90/hr per_person`, `₹150/hr per_group`, `₹200/hr per_person`, `₹200/hr per_group`), visible `+ Rs 50 controller` & `₹120/30-min` `price_note` banners, interactive `+ Select & Price` button, and optional exclusion from billed subtotals unless selected.

---

## 8. Frontend Build & 9. Live Browser Verification Results

- **Production Build (`cd frontend-test && npm run build`):** `vite v6.4.6` built `30` modules in `268ms` (`dist/assets/index-CAsX81Jp.css` `7.45 kB`, `dist/assets/index-CPlcU_ZX.js` `261.16 kB`), exit code `0`.
- **Browser End-to-End Test (`http://127.0.0.1:5173/` against `http://127.0.0.1:8000/`, Chromium):**
  - `Backend Online` (`status: ok | env: development`) confirmed.
  - Console errors across all checks: **`0`**.
  - Verified full Belagavi Preview flow: `18` default results (`0` occurrences of `"nullm"`), toggle `include_unknown_prices` (`18` -> `1`), `Adventure & Fun` + `GAMEBREW` `+ Select & Price` (`OFF-BGM-GAMEBREW-PS5-ROOM` updating subtotal to `150.00 INR group · 75.00 INR/person`), `"Waterfalls"` in `Starting Location` (`0` results + inline helper without mutating `available_time_minutes`), empty location validation clearing stale cards (`18` -> `0`), and `Sample Venues (Demo)` separation (`8` sample results).
  - Re-verified mobile `375x812` across **both** `Belagavi Preview` (`18` cards) and `Sample Venues (Demo)` (`8` cards): `viewport=375`, `html=375`, `body=375`, `maxRight=355 <= 375` (**`0px` horizontal overflow**).

---

## 10. Regression Test Results

- **Command:** `./venv/bin/pytest -v` (in `/Users/khushi/WANDER-AI/backend`)
- **Result:** **`99 passed, 0 failed, 0 skipped, 1 warning in 0.18s`** (up from baseline `98` with `test_belagavi_preview_out_of_scope_location_returns_zero_without_forcing_results`).
- **Warning:** Pre-existing `StarletteDeprecationWarning` in `fastapi/testclient.py` regarding `httpx`.

---

## 11. Remaining Limitations

1. **No Live External Providers:** Live Weather API, Maps/routing API, real-time open/closed clock checks, and live slot availability remain disconnected (explicitly marked unavailable/unknown).
2. **Coordinate & Entry-Fee Gaps in Belagavi Preview:** `9/18` curated Belagavi venues lack exact OSM coordinates (`null`), `17/18` lack known entry/cover fees (`unknown`), and `0/18` venues have verified visit durations or weather suitability.
3. **`frontend-test/` Scope:** `frontend-test/` is a polished React testing console ready for judging Feature 1; the separate teammate production frontend and Feature 2 (Crowd Predictor) remain outside this repository.
4. **Pending Repo Docs/Hygiene:** `README.md` still reflects Stage 8E and no root `.gitignore` exists (left untouched per Stage 11 focus on correctness over unrelated changes).

---

## 12. Exact Judge Demonstration Instructions

1. **Terminal 1 — Start FastAPI Backend:**
   ```bash
   cd /Users/khushi/WANDER-AI/backend
   source venv/bin/activate
   uvicorn main:app --reload --host 127.0.0.1 --port 8000
   ```
2. **Terminal 2 — Start React Frontend:**
   ```bash
   cd /Users/khushi/WANDER-AI/frontend-test
   npm run dev -- --host 127.0.0.1 --port 5173
   ```
3. **Open Browser:** `http://127.0.0.1:5173/` (confirm header shows `Backend Online`).
4. **Recommended Live Demo Walkthrough:**
   - **Step A (Belagavi Default + Honest Unknowns):** Click **Find Belagavi Matches** -> showcases **18** curated Belagavi venues led by **Gokak Falls** (`Free Entry (₹0.00) — parking & incidental costs unknown`) and **Godachinmalki Falls** (`Entry price unavailable` + `Known costs currently ₹0 (subtotal only)`), plus clickable `Verified Sources`.
   - **Step B (Strict Price Filter):** Uncheck `include_unknown_prices` and click **Find Belagavi Matches** -> drops cleanly to **1** verified-free attraction (**Gokak Falls**).
   - **Step C (Interactive Multi-Offering Venue — GAMEBREW):** Re-check `include_unknown_prices`, select **Adventure & Fun**, set Interests to `gaming, ps5`, submit -> opens **GAMEBREW (Tilakwadi)** with 4 separate hourly gaming options and visible `+ Rs 50 controller` / `₹120/30min` caveats. Click **+ Select & Price** on `PS5 Private Room Session` -> backend updates total to `150.00 INR group · 75.00 INR/person`.
   - **Step D (Out-of-Scope Safety):** Type `"Waterfalls"` or `"Bengaluru"` into **Starting Location** -> inline warning clarifies Location vs Interests, and submitting returns **0** matches honestly rather than forcing Belagavi venues.
   - **Step E (Sample vs Real-World Separation):** Click **Sample Venues (Demo)** tab -> clearly displays fictional sample data isolated on `POST /venue-recommendations`.
