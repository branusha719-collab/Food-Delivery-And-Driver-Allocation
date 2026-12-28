# Phase 5 Integration, GenAI, Dispatch & Simulation Documentation

> **Important Scope Disclaimer:** All ML models (ETA regression, late-delivery risk classification, K-Means hotspots, Isolation Forest anomaly detection) and simulation benchmarks were developed and evaluated on the synthetic Bengaluru dataset (`synthetic_bangalore_v1`) and controlled shift simulations. They are **not** calibrated on live production traffic and must not be claimed as live production performance.

---

## 1. Environment Variables

Configure these in `fastapi-backend/.env` (never commit `.env` files or API keys):

| Variable | Default | Description |
|---|---|---|
| `MONGODB_URL` | *(required)* | MongoDB connection string for `food_delivery` database |
| `JWT_SECRET_KEY` | *(required)* | Signing key for JWT auth |
| `JWT_ALGORITHM` | `HS256` | JWT algorithm |
| `CLIENT_ORIGIN` | `http://localhost:5173,http://localhost:5174` | Allowed CORS origins |
| `MAX_ACTIVE_ORDERS_PER_DRIVER` | `1` | Capacity limit per driver |
| `ALLOCATION_STRATEGY` | `fifo` | Dispatch policy: `fifo` \| `nearest` \| `workload_balanced` \| `ml_dispatch` |
| `DRIVER_LOCATION_MAX_AGE_SECONDS` | `300` | Maximum GPS coordinate age (seconds) for location-based dispatch |
| `GENAI_PROVIDER` | `fallback` | `gemini` to call Gemini REST API, or `fallback` for deterministic offline templates |
| `GEMINI_API_KEY` | *(empty)* | Google Gemini API key (used only when `GENAI_PROVIDER=gemini`) |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Gemini model ID |
| `GENAI_TIMEOUT_SEC` | `10.0` | HTTP timeout (clamped `[0.5, 60.0]` seconds) |
| `GENAI_RATE_LIMIT_PER_MINUTE` | `60` | Per-user sliding-window request limit for `/api/genai/*` (`<= 0` disables) |

---

## 2. Required Model Artifacts

Generated under `fastapi-backend/artifacts/` via the Phase 1–3 training scripts (loaded once at FastAPI startup via `MLInferenceService` + `ModelRegistry`):

- **ETA Regression (`artifacts/eta/`):**
  - `eta_best_pipeline.joblib`, `eta_p10_pipeline.joblib`, `eta_p50_pipeline.joblib`, `eta_p90_pipeline.joblib`, `eta_metadata.json`
- **Late-Delivery Risk (`artifacts/late_risk/`):**
  - `late_risk_placement_pipeline.joblib`, `late_risk_metadata.json` *(Note: `late_risk_ready_pipeline.joblib` is never used for unassigned candidate ranking.)*
- **Unsupervised Hotspots (`artifacts/hotspots/`):**
  - `delivery_hotspot_pipeline.joblib` (`K=5`), `pickup_hotspot_pipeline.joblib` (`K=8`), `hotspots_metadata.json`
- **Retrospective Anomaly Detection (`artifacts/anomaly/`):**
  - `isolation_forest_pipeline.joblib`, `anomaly_metadata.json`

If any artifact is missing or corrupted, FastAPI still starts normally; unrelated endpoints continue operating, `/api/ml/health` and `/api/simulation/health` report degraded artifact status, and dependent ML/simulation endpoints return controlled `503 ML_ARTIFACT_UNAVAILABLE` responses.

---

## 3. ML Inference API Contracts (`/api/ml/*`)

All endpoints return `{ "success": bool, "message": str, "errorCode": str | None, "data": ... }`.

| Endpoint | Roles | Purpose |
|---|---|---|
| `GET /api/ml/health` | `admin` | Reports artifact load status, training timestamps, `dataSource`, `productionReady: false` |
| `POST /api/ml/predict/eta` | `customer`, `restaurant`, `admin` | Placement-stage (`PLACED`) ETA + `[p10Minutes, p50Minutes, p90Minutes]` using exact 19 placement features |
| `POST /api/ml/predict/late-risk` | `customer`, `restaurant`, `admin` | Placement-stage (`PLACED`) late-delivery probability, `riskTier` (`LOW\|MEDIUM\|HIGH`), and tuned threshold (`0.45`) |
| `GET /api/ml/orders/{order_id}/insights` | `customer`, `restaurant`, `driver`, `admin` (DB-scoped) | Placement ETA/risk when required order & restaurant fields exist (never fabricates missing fields); retrospective anomaly block only when `status == "DELIVERED"` and lifecycle timings exist |
| `GET /api/ml/hotspots` | `admin` | Returns saved `K=5` delivery-demand zones and `K=8` pickup supply hubs (`pointType=all\|delivery\|pickup`), plus optional `coordinateAssignment` |
| `POST /api/ml/anomalies/score` | `admin` | Retrospective post-delivery Isolation Forest scoring across the 11 operational duration/speed/count features |

---

## 4. Generative AI API Contracts (`/api/genai/*`)

- **Authorization & Grounding:** All DB reads use pre-written, role-scoped queries (`authz.py`, `order_service.get_order`). Gemini never constructs or executes MongoDB queries.
- **PII Protection:** `sanitizers.py` recursively strips sensitive keys (case/separator-insensitive) and redacts emails, phone numbers, JWTs, bearer tokens, and API keys before prompting and in structured outputs.
- **Reliability:** Enforces per-user rate limiting (`429 RATE_LIMIT_EXCEEDED`), input bounds (`question`: `2..600` chars), Gemini response size/type validation (`MAX_RESPONSE_CHARS=16000`), and deterministic offline fallback on timeout, HTTP error, or malformed JSON.

| Endpoint | Roles | Purpose |
|---|---|---|
| `POST /api/genai/ops-briefing` | `admin` | Summarizes authorized order/fleet/restaurant counts + Phase 3 hotspots, separating `observedFacts` from `recommendations` |
| `POST /api/genai/explain-order/{order_id}` | `customer`, `restaurant`, `driver`, `admin` (DB-scoped) | Explains order status and available placement ETA/late-risk insights without exposing private customer/driver PII |
| `POST /api/genai/assistant` | `customer`, `restaurant`, `driver`, `admin` (DB-scoped) | Answers questions grounded strictly in the authenticated user's authorized `observedFacts` |

---

## 5. Dispatch Strategy Configuration & GPS Freshness Policy

- **Configurable Dispatch (`app/services/allocation.py` -> `app/ml/dispatch/backend_adapter.py`):**
  - Controlled via `ALLOCATION_STRATEGY` (`fifo` default, `nearest`, `workload_balanced`, `ml_dispatch`).
  - Always selects strictly from the `candidates` list filtered by `driver_service._eligible_filter()` and revalidated atomically inside `assign_driver()` (single-document claims + compensating rollbacks).
  - Never uses `late_risk_ready_pipeline` for candidate-driver scoring and never treats order-level placement ETA as a candidate-driver travel prediction.
  - Falls back to `fifo` (`drivers[0]["_id"]`) if restaurant coordinates are missing, no eligible driver has fresh GPS, or ML artifacts fail.
- **Driver GPS Freshness Policy:**
  - `PATCH /api/drivers/location` (`driver` role only, `extra="forbid"`) updates the authenticated driver's own `latitude`, `longitude`, and server-side UTC `locationUpdatedAt`.
  - Coordinates are considered valid only if finite, within `[-90, 90]` / `[-180, 180]`, and `0.0 <= (now_utc - locationUpdatedAt).total_seconds() <= DRIVER_LOCATION_MAX_AGE_SECONDS` (default `300s`). Missing, stale, or future timestamps are never fabricated and exclude the driver from location-based selection.

---

## 6. Simulation API Contracts (`/api/simulation/*`)

All simulation endpoints are **admin-only**, execute **strictly in memory** (zero MongoDB reads/writes or live `auto_allocate` calls), reuse cached Phase 2/3 artifacts, and label all results `estimateType: "synthetic_simulation"`.

| Endpoint | Roles | Purpose & Resource Limits |
|---|---|---|
| `GET /api/simulation/health` | `admin` | Reports `simulationReady`, `isolatedFromDatabase: true`, supported strategies/scenarios, and resource caps |
| `GET /api/simulation/scenarios` | `admin` | Lists `bangalore_normal_shift`, `bangalore_surge_stress`, and `custom` presets |
| `POST /api/simulation/run` | `admin` | Runs 1 seed (`nOrders <= 500`, `nDrivers <= 100`, `shiftHours <= 12`) for a selected strategy |
| `POST /api/simulation/compare` | `admin` | Compares 2–4 strategies on identical scenarios across `1..5` unique seeds (`nOrders <= 400`), returning `perSeedRuns` and mean/std `summaryByStrategy` |

---

## 7. Known Limitations
1. **Synthetic training & simulation:** Models and simulation benchmarks reflect `synthetic_bangalore_v1` assumptions rather than live Bengaluru traffic/order telemetry.
2. **Sparse default live records:** Standard orders created without coordinates or weather/traffic fields return `available: false` with `missingFeatures` on `/insights`, and `nearest`/`ml_dispatch` fall back to `fifo` when restaurant/driver GPS is absent.
3. **Single-process GenAI rate limiting:** `enforce_genai_rate_limit` uses an in-memory per-process sliding window; multi-worker deployments should place rate limiting at a shared Redis/gateway layer.
4. **MongoDB atomicity:** Standalone MongoDB / `mongomock` relies on ordered atomic single-document updates and compensating rollbacks rather than replica-set multi-document ACID transactions.

---

## 8. Setup, Artifact Preparation, Running the Backend & Test Suite

```bash
cd fastapi-backend

# 1. Create and activate Python 3.12 virtual environment (via uv or python3.12 -m venv)
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python -r requirements-dev.txt -r requirements-ml.txt

# 2. Configure environment variables (never commit `.env`)
cp .env.example .env
# Edit .env and set MONGODB_URL, JWT_SECRET_KEY, and optional GEMINI_API_KEY

# 3. (Optional / Fresh Clone if artifacts or generated data are absent)
# Regenerate synthetic dataset splits and retrain Phase 2 & 3 artifacts deterministically (seed=42)
.venv/bin/python -m app.scripts.prepare_phase1_data --n-orders 20000 --seed 42
.venv/bin/python -m app.scripts.train_phase2_models --seed 42
.venv/bin/python -m app.scripts.train_phase3_models --seed 42

# 4. Start the FastAPI server (requires reachable MongoDB)
.venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000

# 5. Run the complete test suite (backend + Phase 1-5 ML/GenAI/Dispatch/Simulation)
.venv/bin/python -m pytest app/tests -v
```
