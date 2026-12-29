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
| | `test_drivers.py` | 7 | Going online, accept, decline, reassign |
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
| **Backend total** | `fastapi-backend/app/tests/` | **130** | |
| Data engineering | `test_pipeline.py` | 7 | Quality rules, privacy, Lambda, Spark equals pandas |
| | `test_files.py` | 4 | Excel and CSV input |
| | `test_postgres.py` | 4 | Loading twice, failed load, example SQL |
| | `test_seed_demo.py` | 5 | Demo data is consistent and removable |
| | `test_against_backend.py` | 2 | Pipeline understands the backend's records |
| | `test_against_node.py` | 3 | Same, for the old Node backend |
| | `test_tlc.py` | 2 | Taxi data job (needs PySpark, Java, and Linux or Mac) |
| **Data total** | `data-engineering/tests/` | **27** | |
| Dashboard | `logic.test.js` | 17 | Money, status buttons, dates, CSV safety, roles |
| Smoke test | `scripts/smoke-test.sh` | 7 checks | Pages load, protected routes ask for login |

<!-- LIVE-ML:TESTS -->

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

## 4. Automatic checks on GitHub

`.github/workflows/ci.yml` runs for every pull request and every push to `main` or `ai-ml`:

1. **Backend and ML tests.**
2. **Data tests**, with a real PostgreSQL, Spark and Node.js.
3. **Frontend**: dashboard tests, then both builds.
4. **Docker**: build, start, smoke test, load demo data, run the ETL twice, compare row counts, run the
   example SQL.
5. **Publish images**, only after a merge to `main` and only if everything else passed.

## 5. Results of the current QA round

<!-- TODO-RESULTS: the coordinator fills this section after the last merge. -->

| Suite | Passed | Failed | Skipped | Date |
|---|---|---|---|---|
| Backend and ML | *TODO-RESULTS* | *TODO-RESULTS* | *TODO-RESULTS* | *TODO-RESULTS* |
| Data engineering | *TODO-RESULTS* | *TODO-RESULTS* | *TODO-RESULTS* | *TODO-RESULTS* |
| Dashboard | *TODO-RESULTS* | *TODO-RESULTS* | *TODO-RESULTS* | *TODO-RESULTS* |
| Smoke test, local | *TODO-RESULTS* | *TODO-RESULTS* | – | *TODO-RESULTS* |
| Smoke test, live site | *TODO-RESULTS* | *TODO-RESULTS* | – | *TODO-RESULTS* |
| GitHub Actions run on `main` | *TODO-RESULTS* (link) | | | |

| QA area | Cases | Passed | Bugs found | Bugs fixed |
|---|---|---|---|---|
| API, permissions and security | *TODO-RESULTS* | *TODO-RESULTS* | *TODO-RESULTS* | *TODO-RESULTS* |
| Customer and driver app | *TODO-RESULTS* | *TODO-RESULTS* | *TODO-RESULTS* | *TODO-RESULTS* |
| Restaurant and admin dashboard | *TODO-RESULTS* | *TODO-RESULTS* | *TODO-RESULTS* | *TODO-RESULTS* |
| Data, ML and AI | *TODO-RESULTS* | *TODO-RESULTS* | *TODO-RESULTS* | *TODO-RESULTS* |

**Bugs found and fixed:** *TODO-RESULTS*

**Known open problems:** *TODO-RESULTS*

**Measured speed:** prediction over HTTP *TODO-RESULTS*; time until a status change reaches another
browser *TODO-RESULTS*.

## 6. What is not tested

- Heavy load. The proposal planned a load test; none is in the repository.
- The quality of Gemini's wording.
- Model accuracy on real deliveries, because we have none.
- Recovery after losing the server or its disk.
