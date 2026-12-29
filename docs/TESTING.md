# Testing

## 1. Strategy

| Level | Question it answers | Tool |
|---|---|---|
| Unit | Does one rule work? | pytest, Vitest |
| API | Does an endpoint give the right answer, error and permission? | pytest with FastAPI's test client |
| Data | Are bad records caught, and are good ones loaded unchanged? | pytest, PostgreSQL |
| Machine learning | Do training and prediction work, without future information leaking in? | pytest |
| AI | Are permissions, masking and the fallback correct? | pytest with a fake Gemini |
| Whole system | Do the containers start and work together? | Docker Compose and `scripts/smoke-test.sh` |
| User interface | Does it look right and work on phone and desktop? | Manual and Playwright checks in the QA round |

Tests never touch the real database. Backend tests use an in-memory MongoDB, unless
`TEST_MONGODB_URL` points to a test server.

## 2. Automated suites

Counts were checked with `pytest --collect-only` and by reading the Vitest file, on the code this
document was written for.

| Suite | File | Tests | Covers |
|---|---|---:|---|
| Backend | `test_orders.py` | 12 | Prices, order steps, permissions, cancelling |
| | `test_drivers.py` | 8 | Going online, accept, decline, reassign |
| | `test_records.py` | 4 | Create, read, update, delete |
| | `test_analytics_reports.py` | 19 | Figures, reports, PDF, AI drafts |
| | `test_uploads.py` | 18 | CSV and Excel checks, bad rows, repeats |
| | `test_audit_logs.py` | 7 | What is recorded and who may read it |
| ML | `test_phase1_data.py` | 3 | Generated data and time-based split |
| | `test_phase2_models.py` | 2 | ETA and late-risk training |
| | `test_phase3_unsupervised.py` | 3 | Hotspots and anomalies |
| | `test_phase4_simulation.py` | 7 | Simulator and strategies |
| ML and AI in the API | `test_phase5_stage5a_ml_api.py` | 14 | Predictions, input checks, missing models |
| | `test_phase5_stage5b_genai.py` | 9 | Assistant, masking, fallback, permissions |
| | `test_phase5_stage5c_dispatch.py` | 10 | Driver choice, undoing a failed assignment |
| | `test_phase5_stage5d_simulation.py` | 15 | Simulation API |
| Live predictions | `test_live_predictions.py` | 23 | Weather, areas, estimates, driver choice, accuracy page, few-shot examples |
| Robustness | `test_robustness.py` | 15 | Strange input, two edits at once, access that ends |
| **Backend total** | `fastapi-backend/app/tests/` | **171** | |
| Data engineering | `test_pipeline.py` | 7 | Quality rules, privacy, Lambda, Spark equals pandas |
| | `test_files.py` | 4 | Excel and CSV input |
| | `test_postgres.py` | 4 | Loading twice, failed load, example SQL |
| | `test_seed_demo.py` | 6 | Demo data is consistent and removable |
| | `test_against_backend.py` | 2 | Pipeline understands the backend's records |
| | `test_against_node.py` | 3 | Same, for the old Node backend |
| | `test_tlc.py` | 2 | Taxi data job (needs PySpark, Java, and Linux or Mac) |
| **Data total** | `data-engineering/tests/` | **28** | |
| Dashboard | `logic.test.js` | 27 | Money, status buttons, dates, CSV safety, roles, accuracy wording |
| End to end | `scripts/api_test.py` | 1,754 checks | A running system over HTTP and WebSocket: permissions, simultaneous requests, load, restart |
| Smoke test | `scripts/smoke-test.sh` | 7 checks | Pages load, protected routes ask for login |

The customer app has **no automated tests of its own**. It is covered by the build and by the UI checks of
the QA round.

## 3. How to run them

All commands start in the repository's main folder.

**Backend and ML** (Python 3.12)

```bash
cd fastapi-backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt -r requirements-ml.txt
python -m pytest app/tests -q
```

**Data engineering**

```bash
cd data-engineering
pip install -r requirements-dev.txt
python -m pytest -q -rs          # -rs shows why a test was skipped
```

Tests are skipped when something they need is missing:

| Tests | Need |
|---|---|
| PostgreSQL | `DATABASE_URL` for a test database |
| Spark | `requirements-spark.txt` and Java 17 or 21 |
| Against the backends | The backend's Python packages; `npm ci` in `backend/` |

**Dashboard and both builds** (Node.js 22)

```bash
cd frontend/dashboard && npm ci && npm test && npm run build
cd .. && npm ci && npm run build
```

**Whole system**

```bash
docker compose up -d --build --wait
docker compose run --rm seed
bash scripts/smoke-test.sh
```

**End-to-end API test.** Use a throwaway copy only. It creates accounts and orders, puts all drivers offline
and restarts containers.

```bash
pip install requests websockets pyjwt openpyxl
python scripts/api_test.py
```

## 4. Automatic checks on GitHub

`.github/workflows/ci.yml` runs for every pull request and every push to `main` or `ai-ml`:

1. **Backend and ML tests.**
2. **Data tests**, with a real PostgreSQL, Spark and Node.js.
3. **Frontend**: dashboard tests, then both builds.
4. **Docker**: build, start, smoke test, load demo data, run the ETL twice, compare row counts, run the
   example SQL.
5. **Publish images**, only after a merge to `main` and only if everything else passed.

## 5. Results of the current QA round

29 December 2026.

| Suite | Passed | Failed | Skipped |
|---|---|---|---|
| Backend and ML (pytest) | 171 | 0 | 0 |
| Data engineering (pytest, on a laptop) | 20 | 0 | 7. The Spark, PostgreSQL and Node tests run in GitHub Actions. |
| Dashboard (Vitest) | 27 | 0 | 0 |
| End-to-end API checks (`scripts/api_test.py`) | 1,754 | 0 after fixes | 0 |
| Smoke test, live site | 7 | 0 | – |
| GitHub Actions run on `main` | [latest runs](https://github.com/branusha719-collab/Food-Delivery-And-Driver-Allocation/actions/workflows/ci.yml?query=branch%3Amain) | | |

| QA area | Cases | Result |
|---|---|---|
| API: login, 657 permission checks, 81 status changes, simultaneous requests, dispatch, ML, uploads, load, restart | 1,754 checks | All pass after fixes |
| Restaurant and admin dashboard, in a browser at 6 screen widths | About 370 | No accessibility violations found by axe, no console errors |
| Customer and driver app | About 250 checks: browsing, cart, checkout, tracking, driver, errors, assistant, dark mode, keyboard | 0 after fixes |

### Main bugs found and fixed

- When two people edited a menu at the same time, a dish could be lost.
- A very long image text on one dish could crash the restaurant list.
- Live updates continued after a person had lost access.
- Invalid numbers caused server errors.
- There was no limit on login attempts.
- Cancelled orders were missing from the admin overview.
- Excel showed some characters in exported CSV files wrongly.

### Speed

With 50 people reading at the same time, the system answered about 72 requests a second. On the slowest
page, 95% of answers came within about 1.5 seconds. This was measured on a busy laptop, not on the live
server.

### Known open problems

- PDF reports show letters outside the Latin alphabet as `?`.
- Sending the same new order twice through the API makes two orders.
- When the database stops, the API needs about 29 seconds to report it.
- There is one server, so nothing takes over if it fails.
- The S3 snapshots leave out personal data and are not a full backup.

## 6. What is not tested

- Real phones and a real Safari. The complete order journey and nine admin steps passed on the live site in
  Firefox, Edge, Chrome with an Android screen, and the WebKit engine (used by Safari) with desktop and iPhone
  screens. Headings looked thinner in WebKit on Windows.
- Heavy load on the live server.
- The quality of Gemini's wording.
- Model accuracy on real deliveries, because we have none.
- Recovery after losing the server or its disk.
