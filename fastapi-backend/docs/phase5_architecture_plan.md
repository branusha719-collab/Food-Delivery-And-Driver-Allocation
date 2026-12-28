# Phase 5 Architecture & Implementation Plan (Revised)

> **Status:** Approved architecture direction with safety, GPS, authorization, feature-parity, and simulation-isolation revisions incorporated. Implementation awaits explicit user sign-off.
> **Scope Notice:** All Phase 2–4 ML models were trained/evaluated on `synthetic_bangalore_v1` and are **not** calibrated on live production data.

---

## 1. Revised Architecture & Staged Rollout

```text
FastAPI Lifespan (main.py)
  └─ app.state.ml_service = MLInferenceService(ModelRegistry())  # Singleton cache (loaded once)
       │
       ├── Stage 5A: app/routes/ml.py          (/api/ml/health, /predict/eta, /predict/late-risk,
       │                                        /orders/{id}/insights, /hotspots, /anomalies/score)
       ├── Stage 5B: app/routes/genai.py       (/api/genai/ops-briefing, /explain-order/{id}, /assistant)
       │     └─ app/ml/genai/
       │          ├── authz.py               (DB-query-level role scoping; zero LLM-generated queries)
       │          ├── sanitizers.py          (Secondary PII stripping safeguard)
       │          ├── client.py              (Provider-independent adapter: Gemini env + offline fallback)
       │          └── assistant.py           (Grounded structured-facts prompt & deterministic templates)
       ├── Stage 5C: app/services/allocation.py -> app/ml/dispatch/backend_adapter.py
       │     └── Optional driver GPS endpoint: PATCH /api/drivers/location (with freshness policy)
       └── Stage 5D: app/routes/simulation.py  (/api/simulation/run, /api/simulation/compare)
             └─ Admin-only, read-only/isolated in-memory engine (zero MongoDB writes)
```

### Revised Implementation Stages
- **Stage 5A — ML Inference APIs:** `app/ml/inference.py`, `app/schemas/ml.py`, `app/routes/ml.py`, `main.py` lifespan registration.
- **Stage 5B — Generative AI:** `app/ml/genai/{authz,sanitizers,client,assistant}.py`, `app/routes/genai.py`.
- **Stage 5C — Dispatch Integration:** `PATCH /api/drivers/location` + `app/ml/dispatch/backend_adapter.py` wired into `app/services/allocation.py`.
- **Stage 5D — Simulation APIs & Final Regression Testing:** `app/routes/simulation.py`, comprehensive Phase 5 tests, and full `pytest` regression run.

---

## 2. Revised API Contracts

All endpoints return `{ "success": bool, "message": str, "errorCode": str | None, "data": ... }` and enforce `require_roles(...)`.

### Stage 5A: ML Inference Endpoints (`app/routes/ml.py`)
| Endpoint | Auth / Roles | Request / Params | Response & Guarantees |
|---|---|---|---|
| `GET /api/ml/health` | `admin` | None | Model load status, artifact metadata timestamps, `dataSource: "synthetic_bangalore_v1"`, `productionReady: false` |
| `POST /api/ml/predict/eta` | `customer`, `restaurant`, `admin` | Exact placement features (`MLPredictionRequest`, see Section 5) | `etaMinutes`, `etaInterval: {p10, p50, p90}`, `predictionStage: "PLACED"`, `predictionSource: "ml_model"`, `syntheticModelNotice` |
| `POST /api/ml/predict/late-risk` | `customer`, `restaurant`, `admin` | Exact placement features (`MLPredictionRequest`) | `lateRiskProbability`, `riskTier` (`LOW\|MEDIUM\|HIGH`), `decisionThreshold: 0.45`, `predictionStage: "PLACED"` |
| `GET /api/ml/orders/{order_id}/insights` | Any authenticated role (enforced via `order_service.get_order`) | Path `order_id` | Placement ETA + risk **only if required order/restaurant fields exist** (never invents coordinates/distances); retrospective anomaly block included **only** when `status == "DELIVERED"` and timing fields exist |
| `GET /api/ml/hotspots` | `admin` | Query `pointType: "delivery" \| "pickup" \| "all"` | Saved Phase 3 K-Means clusters (`K=5` delivery zones, `K=8` pickup supply hubs) + metadata |
| `POST /api/ml/anomalies/score` | `admin` | Exact 11 `ANOMALY_NUMERIC_FEATURES` (`AnomalyScoreRequest`) | `isAnomaly`, `decisionScore`, `topFeatureDeviations`, `scope: "retrospective_post_delivery"` |

### Stage 5B: Generative AI Endpoints (`app/routes/genai.py`)
| Endpoint | Auth / Roles | Request | Response |
|---|---|---|---|
| `POST /api/genai/ops-briefing` | `admin` | Optional `{ "includeHotspots": true }` | Aggregate order status summary (`order_service.summarize`) + hotspots verbalized via `groundedFacts` (`providerUsed: "gemini" \| "deterministic_fallback"`) |
| `POST /api/genai/explain-order/{order_id}` | `customer`, `restaurant`, `driver`, `admin` (DB-scoped via `order_service.get_order`) | Path `order_id` | Plain-language status + ETA/risk explanation strictly from authorized facts |
| `POST /api/genai/assistant` | `customer`, `restaurant`, `driver`, `admin` | `{ "question": str, "orderId"?: str, "restaurantId"?: str }` | Grounded answer from DB-authorized records only (never executes LLM-generated DB queries) |

### Stage 5C: Driver Location Endpoint (`app/routes/drivers.py`)
- `PATCH /api/drivers/location` (`driver` role only): accepts `{ "latitude": float (-90..90), "longitude": float (-180..180) }` and updates `latitude`, `longitude`, and `locationUpdatedAt` (UTC) on the driver's `users` document.

### Stage 5D: Simulation Endpoints (`app/routes/simulation.py`)
- `POST /api/simulation/run` (`admin` only): `{ "strategy": "fifo|nearest|workload_balanced|ml_dispatch", "nOrders": 10..400, "nDrivers": 2..80, "shiftHours": 1.0..12.0, "seed": int }`. Runs strictly in memory (`estimateType: "synthetic_simulation"`, zero MongoDB writes).
- `POST /api/simulation/compare` (`admin` only): `{ "nOrders": 10..300, "nDrivers": 2..60, "shiftHours": 1.0..10.0, "seeds": list[int] (1..5 seeds) }`. Compares all 4 strategies in memory with zero DB mutation.

---

## 3. Dispatch Safety & GPS Freshness Policy

### Inspection of Existing Driver Schema & Location State
- `driver_service.DRIVER_FIELDS` currently exposes `("name", "email", "role", "isOnline", "isAvailable", "vehicleType", "rating", "currentWorkload")`.
- Neither `users` (driver accounts), `app/schemas/driver.py`, `app/routes/drivers.py`, nor `backend/src/models/User.js` stores driver GPS coordinates or provides a location-update endpoint.
- Seeded `fastapi-backend/data/restaurants.json` lacks `latitude`/`longitude` (though `order_service.with_restaurants` reads them if present), and `orders` stores `deliveryAddress` string rather than guaranteed `deliveryLatitude`/`deliveryLongitude`.

### Safety Rules for `app/ml/dispatch/backend_adapter.py`
1. **Strict Eligible-List Boundary:** `select_driver(order, restaurant, drivers)` receives `candidates` already filtered by `driver_service.auto_allocate()` (`isActive != False`, `isOnline == True`, `isAvailable != False`, `currentWorkload < MAX_ACTIVE_ORDERS_PER_DRIVER`, not previously `REJECTED`). The adapter may **only** return an `_id` from `drivers` (or `None`); it **never** queries `db.users` to widen candidates or override eligibility.
2. **Preserve Default FIFO Behavior:** `ALLOCATION_STRATEGY` defaults to `"fifo"`, returning `drivers[0]["_id"]` identically to existing `allocation.py` behavior.
3. **Coordinate Freshness Policy (`DRIVER_LOCATION_MAX_AGE_SECONDS`, default `300`):**
   - A driver's `(latitude, longitude)` is valid **only if** both numeric fields exist, are within valid geographic bounds (`[-90, 90]`, `[-180, 180]`), and `locationUpdatedAt` exists and `(now_utc - locationUpdatedAt).total_seconds() <= DRIVER_LOCATION_MAX_AGE_SECONDS`.
   - Missing, non-numeric, out-of-bounds, or stale coordinates are **never** treated as current positions and **never** substituted with city-center defaults.
4. **Safe Fallback Policy:**
   - If `strategy == "fifo"`, return `drivers[0]["_id"]`.
   - If `strategy in ("nearest", "ml_dispatch")` and restaurant `(latitude, longitude)` is missing OR **any** candidate driver lacks fresh valid coordinates, log a structured warning and fall back cleanly to `drivers[0]["_id"]` (or if `strategy == "workload_balanced"` without GPS, rank strictly by `currentWorkload` with `drivers` order as tie-breaker—never inventing distances).
   - If `ml_dispatch` fails inference or `ModelRegistry` has no artifacts, fall back cleanly to `nearest` (if all coordinates are fresh) else `drivers[0]["_id"]`.
5. **No `READY` Model in Candidate Scoring:** `late_risk_ready_pipeline` is explicitly blocked from ranking unassigned candidate drivers.

---

## 4. GenAI Authorization & Privacy Design

1. **DB-Query-Level Authorization (Primary Control):**
   - Every GenAI data fetch runs deterministic, pre-written Python repository queries scoped by the authenticated `user`:
     - `customer`: `order_service.get_order(db, order_id, user)` (`{"customerId": str(user["_id"])}`).
     - `restaurant`: `order_service.get_order(db, order_id, user)` (`{"restaurantId": user["restaurantId"]}`).
     - `driver`: `order_service.get_order(db, order_id, user)` (`{"driverId": str(user["_id"])}`).
     - `admin`: full access; `/api/genai/ops-briefing` restricted via `require_roles("admin")`.
   - Invalid or unauthorized `orderId` / `restaurantId` raises `404`/`403` before any prompt construction.
2. **Zero LLM-Generated Database Queries:** The LLM receives only a read-only, minimal JSON `facts` dictionary and never generates or executes MongoDB filters, pipelines, or code.
3. **PII Sanitization (Secondary Safeguard):** `app/ml/genai/sanitizers.py` strips `email`, `password`, `customerId`, `driverId`, driver `name`, phone numbers, and raw street `deliveryAddress` from `facts` before building prompts or returning structured context.
4. **Provider-Independent Adapter:** `GENAI_PROVIDER=gemini` reads `GEMINI_API_KEY` and `GEMINI_MODEL` from environment variables only (never hardcoded). Missing keys, disabled flags, or API timeouts fall back to `DeterministicFallbackProvider`.

---

## 5. Exact Feature Mapping (Training <-> API Schema Parity)

Inspected directly from `artifacts/eta/eta_best_pipeline.joblib` (`feature_names_in_` and `OneHotEncoder.categories_`) and `delivered_train.parquet`:

### Exact Expected Placement Input Schema (19 Columns — shared by ETA Regression & Placement Late-Risk)
| Training Feature | Type & Units | API Request Field (`MLPredictionRequest`) | Validation / Derivation Rule |
|---|---|---|---|
| `distance_km` | `float` (km, `0.1..30.0`) | `distanceKm` | Required `float > 0` |
| `item_count` | `int` (total qty, `>= 1`) | `itemCount` | Required `int >= 1` |
| `unique_item_count` | `int` (distinct items, `>= 1`) | `uniqueItemCount` | Required `int >= 1`, `<= itemCount` |
| `subtotal_paise` | `int` (minor units paise) | `subtotalPaise` | Required `int >= 0` (no silent rupee conversion) |
| `restaurant_rating` | `float` (`1.0..5.0`) | `restaurantRating` | Required `float` in `[1.0, 5.0]` |
| `restaurant_active_orders` | `int` (`>= 0`) | `restaurantActiveOrders` | Required `int >= 0` |
| `online_drivers_in_zone` | `int` (`>= 0`) | `onlineDriversInZone` | Required `int >= 0` |
| `hour_sin`, `hour_cos` | `float` (`sin/cos(2*pi*ist_hour/24)`) | Derived from `istHour` (`0..23`) | Deterministic trig transform |
| `dow_sin`, `dow_cos` | `float` (`sin/cos(2*pi*dow/7)`) | Derived from `dayOfWeek` (`0..6`) | Deterministic trig transform |
| `is_weekend` | `int` (`0 \| 1`) | Derived from `dayOfWeek >= 5` | Exact match with Phase 1 generator |
| `is_peak_hour` | `int` (`0 \| 1`) | Derived (`12<=h<=14` or `19<=h<=22`) | Exact match with Phase 1 generator |
| `rain_intensity` | `float` (`0.0..1.0`) | `rainIntensity` | Validated consistent with `weatherCondition` |
| `traffic_multiplier` | `float` (`> 0.0`) | `trafficMultiplier` | Required `float` in `[0.5, 4.0]` |
| `cuisine_primary` | `Literal` (8 trained categories) | `cuisinePrimary` | `Beef\|Breakfast\|Chicken\|Dessert\|Pasta\|Pork\|Seafood\|Vegan` |
| `restaurant_zone` | `Literal` (8 Bengaluru zones) | `restaurantZone` | `BLR_BLD\|BLR_CBD\|BLR_HSR\|BLR_IND\|BLR_JAY\|BLR_KOR\|BLR_MAL\|BLR_WHT` |
| `delivery_zone` | `Literal` (8 Bengaluru zones) | `deliveryZone` | Same 8 Bengaluru zones |
| `weather_condition` | `Literal` (4 regimes) | `weatherCondition` | `CLEAR\|CLOUDY\|LIGHT_RAIN\|HEAVY_RAIN` |

*(For `POST /api/ml/anomalies/score`, `AnomalyScoreRequest` maps 1:1 to all 11 `ANOMALY_NUMERIC_FEATURES` with explicit units in minutes, km, km/h, and paise.)*

---

## 6. Revised Testing Strategy

- **Feature Schema Parity Tests:** Verify `MLInferenceService.build_placement_dataframe()` outputs the exact `list(pipeline.named_steps["preprocessor"].feature_names_in_)`, dtypes, and categorical encodings matching Phase 2 pipelines.
- **ML Endpoint Tests:** `/api/ml/*` valid predictions, `422` validation errors (e.g., `uniqueItemCount > itemCount`, negative `subtotalPaise`, invalid zone/weather), `401/403` RBAC checks, and singleton caching test (asserting `joblib.load` is not called per request).
- **Dispatch Safety & GPS Freshness Tests:**
  - `ALLOCATION_STRATEGY=fifo` preserves `drivers[0]` selection.
  - Missing driver coordinates, stale `locationUpdatedAt` (> `DRIVER_LOCATION_MAX_AGE_SECONDS`), missing restaurant coordinates, empty candidate list, and ML exception all fall back safely without ever picking offline/unavailable/over-capacity drivers.
- **GenAI Authorization & Isolation Tests:**
  - Cross-customer (`404`), cross-restaurant (`404`/`403`), and cross-driver (`404`) access denied at DB query level.
  - Customer/driver/restaurant cannot call `/api/genai/ops-briefing` (`403`).
  - Mocked Gemini provider + offline fallback + PII scrubbing checks (emails, passwords, raw street addresses absent from prompts and responses).
- **Simulation Isolation Tests:** Admin-only RBAC (`403` for non-admin), request size caps (`422`), and assertion that MongoDB `orders`, `users`, and `restaurants` counts/documents are completely unchanged after `/api/simulation/run` and `/api/simulation/compare`.
- **Full Regression Suite:** Run `pytest app/tests -v` verifying all 38 existing Phase 0–4 tests plus all new Phase 5 tests pass.
