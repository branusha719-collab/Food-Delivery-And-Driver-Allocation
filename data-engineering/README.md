# Data engineering

This folder is the data engineering part of the project. It does not change anybody else's code.

## 1. What this part does, in plain words

The app saves data in MongoDB in a shape that is good for the app, not for analysis: an order has
its items and history tucked inside it. Data engineering reshapes it into clean, flat tables that
people and models can trust.

    MongoDB, ──► Extract ──► Check quality ──► Transform ──► Load (files, PostgreSQL, report)
    Excel, CSV                   │
                                 └──► bad records go to "quarantine"

| Your task | Meaning | Where it is |
|---|---|---|
| ETL | Extract, Transform, Load: the diagram above | `pipeline/` |
| Pandas | Python library for tables | `pipeline/transform.py` |
| PostgreSQL | A database made for questions in SQL | `pipeline/load_postgres.py`, `sql/examples.sql` |
| Excel and CSV input | The same checks for data from a spreadsheet | `pipeline/extract_files.py` |
| PySpark | Like pandas, but built for data spread over many machines | `spark/` |
| Lambda triggers | Code AWS runs by itself on a timer or when a file arrives | `lambdas/` |
| Data quality checks | Rules such as "total = subtotal + delivery fee" | `pipeline/quality.py` |
| Data dictionary | What every column means | `docs/DATA_DICTIONARY.md` |

Words used in table names: a **fact** table holds events (orders, reviews), a **dim** (dimension)
table holds the things involved (restaurants, users), an **agg** table holds ready-made totals.

## 2. Run it on your laptop (no database, no AWS)

Install [Python 3.12 or newer](https://www.python.org/downloads/) (on Windows tick "Add to PATH") and
[Git](https://git-scm.com/downloads). Open a terminal **in this `data-engineering` folder**.

Windows:

    python -m venv .venv
    .venv\Scripts\activate
    pip install -r requirements-dev.txt

Mac or Linux:

    python3 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements-dev.txt

If Windows says scripts are disabled, use Command Prompt instead of PowerShell.

Then, one command at a time:

    python sample/make_sample_data.py        # makes fake practice data
    python -m pipeline.run --source sample   # runs the ETL
    python -m pytest                         # checks that everything works

Now open:

- `output/quality/report.md`: what is wrong with the data. 6 errors are planted on purpose.
- `output/csv/fact_orders.csv`: the clean orders table (opens in Excel).
- `output/quarantine/orders.json`: the bad orders that were kept out.

The PostgreSQL tests need `DATABASE_URL`; they use a schema of their own and delete it afterwards.
Some tests are skipped until you install PySpark (section 4) or the backend's libraries:
`pip install -r ../fastapi-backend/requirements-dev.txt -r ../fastapi-backend/requirements-ml.txt`

## 3. Run it on the team's real data

The repo has **two** backends: `backend/` (Node) and `fastapi-backend/` (Python). Ask your team
which one is official. The pipeline reads the data of either.

|  | Node | FastAPI |
|---|---|---|
| Address setting in `.env` | `MONGODB_URI` | `MONGODB_URL` |
| Preparation and delivery step times | Not stored (delivery time only) | Stored |
| Driver offers and reviews | Not stored | Stored |

1. Get your team's backend running, so its `.env` file has the database address.
2. Run `python -m pipeline.run --source mongo`

It finds the address by itself. If the two backends point to different databases, it stops and
asks you to put the one you want in `data-engineering/.env` as `MONGODB_URL`. Try it on a
local or test database first.

It only reads from the database. Names, emails, passwords, delivery addresses and comment text
are never written out. The `output/` folder is ignored by Git; do not commit real data.

To test against the Node backend's own code (needs [Node.js](https://nodejs.org/)):
run `npm ci` in `backend/`, then `python -m pytest` here.

### From Excel or CSV

    python -m pipeline.run --source file --input orders.xlsx

`--input` is an Excel file (one sheet per table), a folder of CSV files (one per table) or one CSV
file with only orders. To see the right format, run the sample and use its own output as input:
`--input output/csv`.

- Tables: `orders` (required), `order_items`, `restaurants`, `menu_items`, `users`,
  `driver_assignments`, `reviews`. Column names are in `docs/DATA_DICTIONARY.md`.
- Money is in paise (whole numbers): 25.99 rupees is 2599.
- Times without a time zone are read as UTC. India time is 5:30 ahead, so write
  `2026-12-01 13:00+05:30` if you mean one o'clock in India.
- A rule that needs a missing column is skipped, and the report says which rules were skipped.

### Into PostgreSQL

MongoDB is good for the app. PostgreSQL is good for questions such as "which restaurant earns the
most?". The easiest way is Docker. In the repo's main folder, with `POSTGRES_PASSWORD` in `.env`:

    docker compose up -d --build
    docker compose run --rm --build etl
    docker compose run --rm etl python -m pipeline.verify
    docker compose exec postgres psql -U app -d analytics -f /sql/examples.sql

The second line copies MongoDB to PostgreSQL, the third compares the row counts of both, the fourth
answers five example questions. Run the copy again whenever you want fresh data. It replaces the
old rows, so nothing doubles, and if it fails halfway the old data stays. The table
`data_quality_log` gets one new row per run, as a history.

- `docker compose exec postgres psql -U app -d analytics` lets you type your own SQL (`\q` to leave).
- The app does not need PostgreSQL. If it is down, ordering still works.
- The password is set when the database is first created. Changing `.env` later does not change it.
- If a table's columns change in `schema.py`, drop the old table once; the next run creates it again.
- Without Docker, set `DATABASE_URL=postgresql://user:password@localhost:5432/analytics` in
  `data-engineering/.env`, or add `--postgres` to be told when it is missing. **Careful:** when it is
  set, `--source sample` replaces the tables with sample data too.

### Demo data for a presentation

An empty app is hard to present. This fills MongoDB with 400 orders from the past 30 days, 25
customers, 12 drivers and some reviews (after `docker compose up -d --build`):

    docker compose run --rm seed
    docker compose run --rm seed python -m app.scripts.seed_demo
    docker compose run --rm etl

**This data is generated by a program, not real. Say so when you show it.** The busy lunch and dinner
hours, and the worse reviews for slow deliveries, are there because we programmed them. They are not
discoveries about customers. The restaurants and prices are the app's own sample menus.

- Every generated document has `demo: true`. Running it again replaces only those.
- 12 orders are "in progress" at the moment you run it, so run it shortly before you present.
- Nobody can log in as a demo user. Make your own accounts to click through the app.
- Remove it all: `docker compose run --rm seed python -m app.scripts.seed_demo --remove`

## 4. PySpark

There are two jobs. `spark_job.py` makes the same summaries as pandas from our own orders.
`tlc_demand.py` handles 4.4 million real taxi trips, and `compare_pandas.py` times that job in both
tools. pandas won: about 1.1 seconds against 3.2. Why, and how to run it in Docker without
installing Java: [docs/PUBLIC_DATASET.md](docs/PUBLIC_DATASET.md).

To run `spark_job.py`:

Install [Java 17 or 21](https://adoptium.net/), then:

    pip install -r requirements-spark.txt
    python -m pipeline.run --source sample
    python spark/spark_job.py

**Windows:** Spark often fails to write files there (a `winutils` / `HADOOP_HOME` error). Use WSL
(Ubuntu inside Windows) or Google Colab for this step, or Docker as described in
`docs/PUBLIC_DATASET.md`.

## 5. Lambda triggers

Two functions in `lambdas/handler.py`:

1. `export_snapshot`: on a daily timer, copies the database into S3 (AWS file storage) under `raw/`.
2. `process_upload`: starts by itself when a file lands in `raw/`, runs the checks and ETL, and
   writes results under `processed/`.

Try both with a pretend S3 folder, with no AWS account:

    python lambdas/local_test.py

To deploy for real (optional; needs an AWS account and can cost money, so ask your team first):

1. Install the [AWS CLI](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html)
   and [SAM CLI](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html),
   then run `aws configure`.
2. Find the "AWS SDK for pandas" layer ARN for Python 3.13 in your region
   ([list](https://aws-sdk-pandas.readthedocs.io/en/stable/install.html)). A layer is a ready-made
   bundle of libraries.
3. Put the database online (MongoDB Atlas): AWS cannot reach `localhost` on your laptop. Make a
   read-only database user for this.
4. Run:

       python lambdas/build.py
       cd lambdas
       sam build
       sam deploy --guided

The daily timer is off until you set `ScheduleState` to `ENABLED`. For a production system, keep
the database password in AWS Secrets Manager instead of an environment variable.

## 6. Explaining it in a review

- "Raw data stays untouched. I build clean tables from it, so I can rebuild them at any time."
- "Records that break a rule are quarantined with the rule number, not silently fixed or deleted."
- "Money is stored as whole numbers to avoid rounding errors."
- "Personal data is removed at the first step."
- "Each table is rebuilt from a full snapshot. That is fine at this size; loading only new rows
  (incremental load) is the next step if the data grows."
- "PySpark gives the same daily summary as pandas, and a test compares them."
- "For one month of taxi data pandas is faster, because it fits in memory. Spark is for data that
  does not."
- "Loading PostgreSQL is one transaction: people see the complete old data or the complete new data."

## 7. Problems to tell the owners about

| Problem | Effect | Backend |
|---|---|---|
| Two backends use the same database name and store menus differently | Mixed data is possible; the team should pick one | Both |
| `npm run seed` deletes all restaurants, menu items and orders | Never run it on a shared database | Node |
| Creating an order no longer checks that the item belongs to the restaurant (the check is commented out) | Wrong orders can be saved; rule ORD015 catches them | Node |
| Orders keep no status history | No preparation-time analysis | Node |
| The dashboard's driver screen connects to port 5000 (Node) while the dashboard forwards API calls to 8000 (FastAPI) by default | Live driver updates can break | Frontend |
| Orders placed before 29 Dec 2026, or without a delivery area, have no delivery coordinates | The AI/ML data extractor gives those orders the minimum distance, 0.4 km | FastAPI |
| Menu prices are 10.99 to 34.99 and the delivery fee is 3.50, shown as rupees | They look like dollar prices | FastAPI |
| The same menu item ID appears in more than one restaurant | Join on `restaurant_id` **and** `menu_item_id` | FastAPI |

## 8. Put it on GitHub

The newest team code was on the `ai-ml` branch when this was written (29 Dec 2026), not `main`.
Check with your team which branch to build on. You need write access to the repo.

    git clone https://github.com/branusha719-collab/Food-Delivery-And-Driver-Allocation.git
    cd Food-Delivery-And-Driver-Allocation
    git checkout ai-ml
    git checkout -b feature/data-engineering
    # now copy this data-engineering folder into the repo folder
    git add data-engineering
    git commit -m "Add data engineering: ETL, quality checks, PySpark, Lambda, data dictionary"
    git push -u origin feature/data-engineering

Then open a Pull Request on GitHub from `feature/data-engineering` into `ai-ml`.
