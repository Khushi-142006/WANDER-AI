# WANDER-AI — Complete Project Verification Report (Strict QA Audit)

**Audit Scope:** Strictly read-only end-to-end engineering QA verification of `/Users/khushi/WANDER-AI` (no project source code, datasets, configurations, tests, or dependencies were modified or installed).  
**Inspection Date:** 2026-12-11 (`+05:30`)

---

## Executive Verdicts

| Area | Verdict | Evidence Summary |
|---|---|---|
| **A. BACKEND WORKING** | **PASS** | `98/98` pytest tests pass (`0` failed, `0` skipped, `1` upstream deprecation warning); `uvicorn main:app` boots cleanly and handles all routes with exact `Decimal` arithmetic and strict Pydantic v2 validation. |
| **B. FRONTEND WORKING** | **PARTIAL PASS** | `frontend-test/` builds in `288ms` and runs cleanly at `http://127.0.0.1:5173/` with zero browser console errors and zero mobile overflow (`375x812`) — **but** it is a temporary sample-testing console with no UI wiring for `/belagavi-preview-recommendations` (final production frontend is developed separately). |
| **C. API INTEGRATION WORKING** | **PARTIAL PASS** | All 8 FastAPI endpoints verified live on `http://127.0.0.1:8000`; `frontend-test/` communicates live with `/health`, `/venue-recommendations`, `/recommendations`, and `/activities` in Chromium. `/belagavi-preview-recommendations` works live over HTTP/CORS but has no UI client in `frontend-test/`. |
| **D. END-TO-END WORKING** | **PARTIAL** | Sample/demo end-to-end flow (`Browser -> Vite -> FastAPI -> Dataset -> UI`) works completely in browser. Real-world Belagavi preview flow is verified up to live HTTP API responses, not yet in browser UI. |
| **E. EXPERIMENTAL REAL-WORLD PREVIEW WORKING** | **PASS (API/Data Only)** | `POST /belagavi-preview-recommendations` cleanly serves all **18** curated Belagavi venues and **4** verified hourly offerings with zero sample fallback or leakage, enforcing all unknown-data safeguards. |
| **F. PRODUCTION READY** | **FAIL / NOT READY** | Blocked by disconnected live Weather & Maps APIs, `0/18` verified durations/weather/operational status/live availability, `9/18` unmapped coordinates, `17/18` unknown entry prices, missing `.gitignore`, stale `README.md`, and temporary-only frontend. |

---

## 1. Project Environment

| Component | Observed Value | Status |
|---|---|---|
| **OS / Workspace** | macOS (`/Users/khushi/WANDER-AI`) | Verified |
| **System Python** | `Python 3.13.17` | Verified |
| **Backend Virtualenv Python** | `backend/venv/bin/python` -> `Python 3.13.17` | Verified |
| **Node.js / npm** | `v24.22.2` / `11.19.1` | Verified |
| **Backend Key Packages** | `fastapi==0.166.0`, `uvicorn==0.56.0`, `pydantic==2.14.4`, `pydantic_core==2.50.5`, `python-dotenv==1.2.4`, `httpx==0.29.0`, `pytest==9.2.0` | Verified |
| **Missing Test Package** | `pytest-cov` **not installed** in `backend/venv` | Reported (NOT TESTED coverage %) |
| **Frontend Packages** | `react ^19.0.0`, `react-dom ^19.0.0`, `@vitejs/plugin-react ^4.3.4`, `vite ^6.0.0` (`node_modules/` installed) | Verified |
| **Env Config Files** | `backend/.env.example`, `frontend-test/.env.example` present; no real `.env` files committed | Verified |

---

## 2. Project Structure Inspected

- `backend/` — `main.py`, `requirements.txt`, `.env.example`, `models/` (`schemas.py`, `__init__.py`), `data/` (`belagavi_venues_offerings.json`, `sample_venues_offerings.json`, `sample_activities.json`, `venue_loader.py`, `legacy_adapter.py`, `loader.py`, `__init__.py`), `routes/` (`activities.py`, `recommendations.py`, `venue_recommendations.py`, `belagavi_preview.py`, `__init__.py`), `services/` (`config.py`, `location_service.py`, `pricing_service.py`, `recommendation_service.py`, `venue_recommendation_service.py`, `weather_service.py`, `__init__.py`), `tests/` (`conftest.py` + 9 test modules).
- `frontend-test/` — Temporary Vite + React testing app (`src/App.jsx`, `src/App.css`, `src/index.css`, `src/main.jsx`, `package.json`, `vite.config.js`, `dist/`).
- `docs/` — `FEATURE_1_FRONTEND_INTEGRATION.md`, now joined by `COMPLETE_PROJECT_QA_REPORT.md`.
- `README.md` — Present at repository root (stale at Stage 8E state — see Findings).
- **Missing:** No root `.gitignore` file.

---

## 3. Exact Commands Executed & Actual Outputs

1. **Environment & Structure Audit:**
   - `python3 --version`, `./backend/venv/bin/python --version`, `node -v`, `npm -v`, `./backend/venv/bin/pip list`, `ls -la backend/.env* frontend-test/.env*`
2. **Backend Automated Tests (`cd backend`):**
   - `./venv/bin/pytest -v` → **`98 passed, 1 warning in 0.17s`** (`98` collected, `0` failed, `0` skipped; warning: `StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated; install httpx2 instead.` in `venv/.../fastapi/testclient.py:1`).
   - `./venv/bin/pytest --cov=. --cov-report=term-missing` → exited with `ERROR: unrecognized arguments: --cov=. --cov-report=term-missing` (`pytest-cov` not installed).
3. **Dataset & Pricing Audit (`./venv/bin/python -c ...`):**
   - Verified `sample_venues_offerings.json` (`6` venues, `7` offerings), `sample_activities.json` (`9`), `adapt_legacy_activities()` (`9` venues, `7` offerings), `load_combined_sample_venue_dataset()` (`15` venues, `14` offerings), and `load_real_world_venues_and_offerings()` (`18` venues, `4` offerings).
   - Verified all 7 `PricingUnit` formulas (`FREE`, `PER_PERSON`, `PER_GROUP` uncapped & capped, `PER_TABLE`, `PER_HOUR` `ceil_hour` & `exact_pro_rata`, `FLAT_FEE`, `UNKNOWN`).
4. **Live Backend & Endpoint Matrix (`uvicorn main:app --host 127.0.0.1 --port 8000` + `httpx.Client`):**
   - Tested `GET /`, `/health`, `/activities`, `/docs`, `/openapi.json`, `POST /recommendations`, `POST /venue-recommendations`, and 14 cases against `POST /belagavi-preview-recommendations`.
5. **Frontend Production Build (`cd frontend-test`):**
   - `npm run build` → `vite v6.4.6` built `30 modules` cleanly in `288ms` (`dist/index.html` `0.44 kB`, CSS `6.63 kB`, JS `252.93 kB`).
6. **Live Browser End-to-End Verification (`vite --host 127.0.0.1 --port 5173` + `browser` subagent):**
   - Verified desktop (`1280x800`) and mobile (`375x812`) against `uvicorn` on `:8000`, tested Venue Discovery default (`8` matches), `include_unknown_prices=true` (`9` matches), invalid input handling, Legacy Recommendations (`7` matches), Legacy Activities (`9` records), and console/overflow checks.
7. **Security & Path Scan (`grep -rn` across `backend/` and `frontend-test/`):**
   - Checked `.env*`, hardcoded `/Users/` paths, API key patterns, and `.gitignore`.

---

## 4. Phase-by-Phase Results

### Phase 2 — Backend Test Suite Results
- **Collected:** `98` tests (`0` errors, `0` failures, `0` skipped).
- **Test Quality Assessment:** Meaningful integration and unit tests covering schema invariants (`test_venue_schemas.py`), data loader rejection rules (`test_venue_data.py`), exact unrounded Decimal pricing, bidirectional live routing vs non-live mock routing (`test_venue_recommendations.py`), real-world provenance enforcement, GAMEBREW hourly pricing/enum checks, unknown weather/duration/coordinate/facility handling (`test_real_world_provenance.py`), and dynamic safeguard tests (`test_belagavi_preview.py`). External weather/maps providers are explicitly tested via unconfigured-env and mock protocol classes rather than hitting paid live APIs.

### Phase 3 — Dataset Integrity Results
- **Sample/Demo Dataset (`PASS`):** `sample_venues_offerings.json` = **6 venues / 7 offerings**; `sample_activities.json` = **9 activities**; `adapt_legacy_activities()` = **9 venues / 7 offerings**; combined sample dataset = **15 venues / 14 offerings**.
- **Real-World Belagavi Dataset (`PASS`):** `belagavi_venues_offerings.json` = **18 venues / 4 offerings**:
  - Unique venue IDs: `True` (`18`); unique offering IDs: `True` (`4`).
  - Zero `is_sample_data=True` records (`False`); zero `sample_demo` sources across all **64** `SourceReference` objects.
  - All 4 GAMEBREW offerings (`OFF-BGM-GAMEBREW-PC-GAMING`, `OFF-BGM-GAMEBREW-PS5-ROOM`, `OFF-BGM-GAMEBREW-SIM-RACING`, `OFF-BGM-GAMEBREW-POOL-TABLE`) reference `VEN-BGM-GAMEBREW-TILAKWADI` with verified enum types (`pc_gaming`, `console_gaming`, `sim_racing`, `billiards_pool`) and `per_hour` pricing.
  - Deferred/excluded candidates (`CVPI Khanapur`, `Bhimgad Adventure Camp` & `Nature Walk`) absent from `venues`/`offerings` and documented under `dataset_info.excluded_or_deferred_candidates`.

### Phase 4 — API Endpoint Live Test Results (`http://127.0.0.1:8000`)

| Endpoint & Case | HTTP Status | Observed Result |
|---|---|---|
| `GET /`, `/health`, `/docs`, `/openapi.json` | `200` | Healthy, valid metadata & Swagger UI |
| `GET /activities` (all / `category=bad` / blank `interest`) | `200` / `422` / `422` | `9` records; invalid filters rejected properly |
| `POST /recommendations` (valid / invalid) | `200` / `422` | `7` sample matches (`contains_sample_data=True`); invalid rejected |
| `POST /venue-recommendations` (default / surprise / `pet_friendly=True`) | `200` | `14` matches / `14` (`surprise_me_applied=True`) / `['VEN-SAMPLE-CAFE-001']`, `contains_sample_data=True` |
| `POST /belagavi-preview-recommendations` (default `include_unknown=False`) | `200` | `1` match (`VEN-BGM-GOKAK-FALLS`), `sample=False`, `leak=False` |
| `POST /belagavi-preview-recommendations` (`include_unknown=True` / `Surprise Me`) | `200` | `18` matches, `sample=False`, `leak=False` |
| `POST /belagavi-preview-recommendations` (`Food & Cafés`) | `200` | `7` matches (`sample=False`, `leak=False`) |
| `POST /belagavi-preview-recommendations` (`Budget 0`, `unknown=False`) | `200` | `1` match (`VEN-BGM-GOKAK-FALLS`, verified free entry) |
| `POST /belagavi-preview-recommendations` (`Budget 100` + `PC Gaming`, `group=2`) | `200` | `1` match (`₹90 pp <= 100`), `calculated_group_cost="180.00"` |
| `POST /belagavi-preview-recommendations` (`Time 30m` + `Sim Racing` `60m`) | `200` | `0` matches (duration filter enforced) |
| `POST /belagavi-preview-recommendations` (`Belagavi Fort` `10km` verified origin) | `200` | `3` matches (`BELAGAVI-FORT`, `KAMALA-BASADI`, `MELANGE-THE-FERN`), missing-coord venues excluded |
| `POST /belagavi-preview-recommendations` (`parking=True` / `parking=False`) | `200` | `3` verified parking cafés / `0` matches (unknown never satisfies `False`) |
| `POST /belagavi-preview-recommendations` (`weather=sunny` / `weather=any`) | `200` | `0` matches (unknown weather excluded) / `18` matches |
| `POST /belagavi-preview-recommendations` (`selected_offering_ids=["NOPE"]` / invalid ranges) | `422` / `422` | Clear detail errors; zero crashes |

### Phase 5 — Pricing & Recommendation Correctness
- **Verified Exact Decimal Formulas:**
  - `FREE`: `0` -> `0.00`
  - `PER_PERSON` (`125.00`, group `3`): `375.00` group / `125.00` pp
  - `PER_GROUP` (`500.00`, no cap, group `7`): `500.00` group / `71.43` display (`exact 71.4285...` compared unrounded)
  - `PER_GROUP` (`500.00`, `unit_capacity=6`, group `7`): `2` units -> `1000.00` group / `142.86` pp
  - `PER_TABLE` (`500.00`, `unit_capacity=4`, group `5`): `2` tables -> `1000.00` group / `200.00` pp
  - `PER_HOUR` (`150.00`, `per_group`, `ceil_hour`, `75` min): `2` billed hours -> `300.00` group / `100.00` pp
  - `PER_HOUR` (`150.00`, `per_person`, `exact_pro_rata`, `90` min, group `2`): `450.00` group / `225.00` pp
  - `FLAT_FEE` (`100.00`, group `3`): `100.00` group / `33.33` display (`exact 33.3333...`)
  - `UNKNOWN`: `is_known=False`, `exact_group_cost=None`, `display_group_cost=None`
- **Gokak Falls & GAMEBREW Special Cases:** Confirmed `UNKNOWN` entry charges never become zero; GAMEBREW returns `venue_only` + `4` `optional_offerings` without selection, or calculates hourly group/pp sums when an offering is selected (`optional_offerings` excluded from totals). See Medium Findings M2 and M3 below for presentation caveats.

### Phase 6 & 7 — Frontend Build, Browser QA & End-to-End Results
- **Production Build:** `npm run build` (`vite build`) passed in `288ms` with zero errors/warnings.
- **Browser QA (`http://127.0.0.1:5173/` against live backend on `:8000`):**
  - `GET /health`: Rendered `Backend Online` (`status: ok | env: development`). Zero console errors.
  - Default Venue Discovery: Returned `8` conditional sample matches with `Contains Sample / Demo Data`, `Optional Offerings (Shown Separately — Not Added to Total)`, `Distance unavailable`, and `Conditional (Travel Time Unverified)` badges.
  - `include_unknown_prices=true`: Returned `9` matches (`VEN-SAMPLE-HER-001` added), explicitly rendering `Entry price unavailable` and `Known costs currently ₹0 (subtotal only) — Final cost unavailable — some prices are unknown.` + full `Pricing Notice`.
  - Invalid inputs: Empty location triggered `Validation Error: Location must contain at least 2 characters.`; Available Time `0` triggered browser `min="1"` validation cleanly.
  - Legacy tabs: `POST /recommendations` returned `7` results; `GET /activities` returned `9` cards.
  - Mobile (`375x812`): `body` width `375px` with `0` overflowing elements.
  - **Gap:** `frontend-test/` has **no** Belagavi real-world preview tab; only sample endpoints were exercisable in the UI.

### Phase 8 & 9 — Security, Configuration & Feature Boundary Audit
- **Secrets / Paths:** Zero hardcoded real API keys, zero committed `.env` files, and zero hardcoded `/Users/` paths inside Python/JS source files. Only `__pycache__/*.pyc` bytecode headers contain build paths.
- **CORS:** Restricted to localhost dev ports (`5173`, `3000`) by default (`backend/main.py:25-37`).
- **Feature Boundaries:** Strict separation preserved between `/venue-recommendations` (sample) and `/belagavi-preview-recommendations` (real-world only, no sample fallback). Feature 1 is purely deterministic/rule-based (`WEIGHT_*` sum = `100.0`). Feature 2 (Tourist Crowd Predictor) is neither implemented nor falsely claimed.

---

## 5. Classified Findings & Known Issues

### CRITICAL
- None found.

### HIGH
1. **[HIGH] Belagavi Real-World Preview Endpoint Not Wired Into Any Frontend UI in Repo**  
   - **Location:** [App.jsx](file:///Users/khushi/WANDER-AI/frontend-test/src/App.jsx#L376-L380), [App.jsx](file:///Users/khushi/WANDER-AI/frontend-test/src/App.jsx#L542-L566)  
   - **Details:** `frontend-test/` exposes tabs only for `/venue-recommendations`, `/recommendations`, and `/activities`. End-to-end browser verification of `POST /belagavi-preview-recommendations` cannot be executed inside the repository UI yet (documented for the teammate frontend in [FEATURE_1_FRONTEND_INTEGRATION.md](file:///Users/khushi/WANDER-AI/docs/FEATURE_1_FRONTEND_INTEGRATION.md)).
2. **[HIGH] Production Blockers Still Unresolved**  
   - **Location:** [weather_service.py](file:///Users/khushi/WANDER-AI/backend/services/weather_service.py), [location_service.py](file:///Users/khushi/WANDER-AI/backend/services/location_service.py), [belagavi_venues_offerings.json](file:///Users/khushi/WANDER-AI/backend/data/belagavi_venues_offerings.json)  
   - **Details:** No live Weather API or Maps/routing provider connected; `0/18` Belagavi venues have verified visit duration, weather suitability, live operational status, or live offering slot availability; `9/18` lack attraction coordinates; `17/18` lack known entry fees.

### MEDIUM
1. **[MEDIUM] `frontend-test` Renders `"nullm"` if Connected to Unknown-Duration Venues**  
   - **Location:** [App.jsx](file:///Users/khushi/WANDER-AI/frontend-test/src/App.jsx#L1009)  
   - **Details:** ``Conditional: ${rec.total_selected_duration_minutes}m visit/activity (travel unverified)`` lacks a `null` guard. All 18 current Belagavi standalone venues have `estimated_visit_duration_minutes: null`.
2. **[MEDIUM] Offering `price_info.price_note` Not Surfaced in `CostBreakdown.pricing_notes` or `frontend-test` Cards**  
   - **Location:** [pricing_service.py](file:///Users/khushi/WANDER-AI/backend/services/pricing_service.py#L246-L256), [App.jsx](file:///Users/khushi/WANDER-AI/frontend-test/src/App.jsx#L161-L191)  
   - **Details:** Caveats like GAMEBREW PS5's `+ Rs 50 controller` exclusion and `₹120/30-min` options live only on `offering.price_info.price_note` / `description`, not `cost_breakdown.pricing_notes`, and `OfferingListSection` in `frontend-test` does not render `price_note`.
3. **[MEDIUM] Gokak Falls Free Entry Sets `is_final_total_confirmed=True` Without Unknown-Parking Disclaimer**  
   - **Location:** [pricing_service.py](file:///Users/khushi/WANDER-AI/backend/services/pricing_service.py#L290-L294)  
   - **Details:** `VEN-BGM-GOKAK-FALLS` returns `budget_fit_status="confirmed_within_budget"`, `is_final_total_confirmed=True`, `total_group_cost="0.00"`, `pricing_notes=[]` even though `parking_available.verification_status` is `"unknown"`. Frontends must scope this confirmation strictly to *entry fee + selected offerings*.
4. **[MEDIUM] `frontend-test` Keeps Stale Results Visible on Validation Error & Shows Only One Facility**  
   - **Location:** [App.jsx](file:///Users/khushi/WANDER-AI/frontend-test/src/App.jsx#L347-L349), [App.jsx](file:///Users/khushi/WANDER-AI/frontend-test/src/App.jsx#L1044-L1050)  
   - **Details:** Observed in live browser QA: submitting empty location displays `Validation Error` banner while leaving previous `Results (9 venues)` below it. Cards also display only `pet_friendly` and omit `venue.sources`.
5. **[MEDIUM] `README.md` Outdated Relative to Stages 9A–10A**  
   - **Location:** [README.md](file:///Users/khushi/WANDER-AI/README.md#L29), [README.md](file:///Users/khushi/WANDER-AI/README.md#L146-L154), [README.md](file:///Users/khushi/WANDER-AI/README.md#L237-L246)  
   - **Details:** Still documents `80` tests instead of `98`, omits `POST /belagavi-preview-recommendations`, omits `belagavi_venues_offerings.json` and `docs/`, and claims `"No verified real-world venue data"`.
6. **[MEDIUM] Missing Root `.gitignore`**  
   - **Location:** Repository root (`/Users/khushi/WANDER-AI`)  
   - **Details:** No `.gitignore` file exists to prevent committing `backend/venv/`, future `.env` secrets, `frontend-test/node_modules/`, `dist/`, `__pycache__/`, or `.pytest_cache/`.

### LOW
1. **[LOW] Legacy App-Level OpenAPI Description**  
   - **Location:** [main.py](file:///Users/khushi/WANDER-AI/backend/main.py#L42-L46)  
   - **Details:** App description mentions only the 3 legacy categories rather than mentioning Venue + Offering discovery and Belagavi preview isolation.
2. **[LOW] Dependency & Tooling Minor Gaps (`pytest-cov`, `httpx` Warning, Unpinned Direct `pydantic`)**  
   - **Location:** [requirements.txt](file:///Users/khushi/WANDER-AI/backend/requirements.txt#L1-L5)  
   - **Details:** `pytest-cov` is not installed; `httpx==0.29.0` triggers `StarletteDeprecationWarning` on `TestClient`; `pydantic` (`2.14.4`) is installed transitively via `fastapi` rather than pinned explicitly in `requirements.txt`; `pandas`/`numpy` from original project scope are unused/uninstalled (consistent with rule-based engine).

### NOT TESTED
- **External Live Weather API & Maps/Routing API Calls:** Disconnected by design (`WEATHER_API_KEY` / `MAPS_API_KEY` unconfigured; only mocked/unconfigured paths verified).
- **Automated Line/Branch Coverage %:** `pytest-cov` is not installed in `backend/venv`.
- **Browser Network-Offline Banner Behavior (`frontend-test`):** Code-inspected at [App.jsx](file:///Users/khushi/WANDER-AI/frontend-test/src/App.jsx#L264-L270) and [App.jsx](file:///Users/khushi/WANDER-AI/frontend-test/src/App.jsx#L386-L391), not triggered while `uvicorn` remained stopped in browser.
- **Real-World Belagavi Preview Through Final React Frontend:** Final React app is owned by another teammate and does not exist in this repository.

---

## 6. Recommended Next Step (Before Code Changes)

- **For Repo Hygiene & Team Readiness:** Create a root `.gitignore`, update [README.md](file:///Users/khushi/WANDER-AI/README.md) to match Stage 10A (`98` tests, `/belagavi-preview-recommendations`, `docs/`), and either wire `POST /belagavi-preview-recommendations` safely into `frontend-test/` (fixing the `nullm` guard, `price_note`, and `venue.sources`) **or** hand [FEATURE_1_FRONTEND_INTEGRATION.md](file:///Users/khushi/WANDER-AI/docs/FEATURE_1_FRONTEND_INTEGRATION.md) directly to the teammate building the final React frontend.
