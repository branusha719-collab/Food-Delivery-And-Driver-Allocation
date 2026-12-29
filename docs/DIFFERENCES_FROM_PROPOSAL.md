# What changed from the first proposal

The first version of our proposal (1.0, November 2026) was a plan. Version 2.0 (December 2026) already includes
these changes. This page lists what we built differently, and what
we did not build. Each point was checked against the code.

## 1. Changed on purpose

| Proposal | What we built | Why |
|---|---|---|
| PostgreSQL on Amazon RDS | PostgreSQL 17 in a container on the same server | Lower cost, and our data is small. The price: no managed backups, and it shares the server. |
| HTTPS through Nginx | Caddy in front of Nginx | Caddy gets and renews the certificate by itself. |
| Dashboards and reports read PostgreSQL | They read MongoDB. PostgreSQL is for SQL analysis. | Figures are up to date at once, and the app works without PostgreSQL. |
| Admin upload goes to S3 and starts Lambda | Admin upload is checked with pandas and saved in MongoDB. Lambda is started by the nightly snapshot arriving in S3. | The admin gets the result and the list of bad rows immediately. |
| Lambda extracts the data on a schedule | A script on the server sends the snapshot to S3. Lambda then cleans it. | MongoDB is not reachable from outside the server. |
| Linear Regression, Random Forest and Gradient Boosting for ETA | Ridge (a linear regression), Random Forest and Histogram Gradient Boosting, plus two simple baselines | Same families. Ridge is steadier with related features. |
| Decision Tree, KNN and Random Forest for late risk | Logistic Regression, Random Forest and Histogram Gradient Boosting, with and without calibration | We chose a simple linear model and two tree ensembles. **We did not train KNN or a single decision tree.** |
| 80/20 random split | 70/15/15 split by time | Testing on later orders is closer to real use, and the middle part is for choosing the model. |
| Tool calling for the assistant | Our code collects the permitted facts, then the model writes one answer | Simpler, and the model never decides what to read. |
| Folder names `routers/`, `etl/`, `ml_models/` inside `backend/` | `routes/`, `data-engineering/`, `app/ml/` | Same separation, other names. |

## 2. The most important difference: the training data

The proposal said we would train on **public** delivery data first and use our simulator second.

**All our models are trained and tested on simulated data only:** 20,000 generated Bengaluru orders
(`synthetic_bangalore_v1`), of which 18,389 are delivered. There is no public delivery dataset in the
project.

What this means:

- The scores show that the method works on data that follows our simulator's rules. They do **not** show
  how accurate the models would be for real customers.
- The simulator adds random noise and rare faults, so the scores are not perfect.
- The application says this next to its predictions.

We do use one real public dataset, New York taxi trips (4.4 million rows), but only for the PySpark work.

## 3. Results that did not match our hope

The proposal's main question was whether ML-assisted dispatch beats rule-based dispatch.

**Our answer: not clearly.** In the simulator, ML-assisted dispatch is much better than
first-come-first-served, but about equal to the simple nearest-driver rule. It has slightly fewer late
orders in a normal shift (5.2% against 6.1%) and a slightly longer average time (38.9 against 38.5
minutes), and drivers travel about 24% further. The differences in time and lateness are smaller than the
variation between runs.

pandas was also faster than Spark on one month of taxi data (about 1.1 against 3.2 seconds). Details are
in the [final report](FINAL_REPORT.md#7-machine-learning-results).

## 4. Partly built

| Planned | Now | Missing |
|---|---|---|
| Exact distance for each order | Distance to the centre of one of eight areas | Looking up the real address |
| Live traffic | An estimate from the hour, weekday, zone and rain | A traffic service |
| Table `ml_predictions` to watch accuracy | Prediction and real time are saved on each order in MongoDB and compared on the model accuracy page | The PostgreSQL table; automatic warnings |
| Hotspot heatmap | A chart of named areas by latitude and longitude | A real map |
| Live driver map | The order page has an OpenStreetMap map with the driver's last shared position (GPS every 10 seconds while delivering). Roads are stored for the sample restaurants | The exact address; turning directions inside the app |
| Trip history and earnings | List of today's deliveries; the API has the history | Earnings |
| Review themes | Review summary for the restaurant | The customer screen sends stars without a comment |
| Delay messages | Late risk is available to staff | AI-written delay messages to customers |
| CloudWatch alarms for dispatch, pipeline and late risk | Alarms for server errors and server failure | The other three |
| Cost cap for the AI key | Request limit per user | A cap in our code |

## 5. Not built

- **Hungarian batch assignment.** The proposal called this the stretch goal. We compared a
  workload-balancing rule instead.
- **Comparing three prompt versions on 30 questions.**
- **Dish customisation** (extra toppings and so on) and the **simulated payment screen**. Customers pay
  cash on delivery.
- **Tables `dim_zone`, `dim_time` and `agg_hourly_demand`** in PostgreSQL. Hourly demand is answered by an
  SQL query.

## 6. Built in addition

- Audit log of logins, order changes, menu changes and account changes.
- Admin operations briefing.
- Limit on login attempts.
- End-to-end API test with 1,754 checks, including a small load test.
- Dispatch simulator that can be run from the dashboard.
- A likely range for the arrival time, not only one number.
- An explanation of every automatic driver choice.
- Quality rules with a quarantine for bad records, and Excel or CSV as a second input.
- Automatic comparison of row counts between MongoDB and PostgreSQL.
- Alarm emails and access to the server without SSH.

## 7. The two backends

`backend/` is the Node.js mini project. The proposal planned to rewrite it in Python, and
`fastapi-backend/` is that rewrite. The old folder stays for reference. The data pipeline's tests also
use it, because the pipeline can read data from both. It is not part of Docker Compose and not deployed.

## 8. Menu prices and the trained models

Menu prices run from ₹129 to ₹419. The models were trained when the same dishes cost about a
twelfth of that, so `MODEL_PRICE_SCALE` in `app/ml/config.py` turns an order's value back into the
units the models learned before every prediction. This keeps the published accuracy figures valid
without training again. To move an older database to the new prices, run
`python -m app.scripts.seed_restaurants --prices-only`.

## 9. New kitchens and the trained models

The sample menus have no beef or pork. The kitchens that served them became Indian, Vegetarian, Asian,
Middle Eastern and grilled chicken restaurants at the same locations. The models were trained before these
cuisines existed, so `CLOSEST_TRAINED_CUISINE` in `app/ml/data/synthetic_generator.py` gives the models
the trained cuisine with the most similar cooking time (Indian counts as Chicken, for example).

To bring an older database to these menus, run `python -m app.scripts.seed_restaurants`. It resets the menus
of the 24 sample restaurants, so dishes added to them by hand are lost.
