# Final project report

**Project:** Foodgy, food delivery and driver allocation
**Team:** 404 Error Found – Arpitha S Patil, Abhishek Kumar A, Nandana Umesh, Srivallaba Datta,
Anusha B R, Sunil J
**Date:** December 2026

## Documents

| Guide asks for | Where |
|---|---|
| Project proposal | Submitted separately. Changes: [DIFFERENCES_FROM_PROPOSAL.md](DIFFERENCES_FROM_PROPOSAL.md) |
| Software Requirement Specification | [SRS.md](SRS.md) |
| System architecture | [ARCHITECTURE.md](ARCHITECTURE.md) |
| Database design | [DATABASE.md](DATABASE.md) |
| Dataset documentation | [Simulated orders](../fastapi-backend/docs/phase1_dataset_eda.md), [data dictionary](../data-engineering/docs/DATA_DICTIONARY.md), [taxi data](../data-engineering/docs/PUBLIC_DATASET.md) |
| Machine learning documentation | Section 7 below; full tables: [ETA and late risk](../fastapi-backend/docs/phase2_model_report.md), [hotspots and anomalies](../fastapi-backend/docs/phase3_unsupervised_report.md), [dispatch](../fastapi-backend/docs/phase4_simulation_report.md) |
| AI documentation | [AI.md](AI.md) |
| Data engineering documentation | [data-engineering/README.md](../data-engineering/README.md) |
| AWS documentation | [ARCHITECTURE.md, section 6](ARCHITECTURE.md#6-deployment-on-aws), [AWS guide](../deploy/aws/README.md) |
| Testing report | [TESTING.md](TESTING.md) |
| Demonstration | [DEMO_GUIDE.md](DEMO_GUIDE.md) |

## 1. Introduction

Foodgy is a web application for ordering food and allocating drivers. It began as a mini project with a
Node.js backend. For the main project we rebuilt the backend in Python and added a data pipeline, machine
learning, generative AI and a deployment on AWS.

## 2. Problem statement

Delivery platforms promise a time and often miss it. The time depends on distance, cooking, traffic,
weather and free drivers. A simple dispatch rule ignores most of this. Restaurants and administrators
also spend time collecting numbers by hand to understand what went wrong.

## 3. Objectives

| Objective | Result |
|---|---|
| Full-stack application for four roles | Reached |
| Automated data pipeline with pandas, PostgreSQL, S3 and PySpark | Reached |
| Models for delivery time, late risk, hotspots and anomalies | Reached, on simulated data only |
| Test whether ML-assisted dispatch beats simple rules | Tested. It beats first-come-first-served, but not clearly the nearest-driver rule. |
| Three generative AI features that use real application data | Reached |
| Deployment on AWS with monitoring and cost control | Reached |

## 4. Architecture

React apps talk to a FastAPI backend through Nginx. MongoDB holds live data. The models are loaded inside
the backend. A pipeline copies clean data to PostgreSQL and S3. Diagrams are in
[ARCHITECTURE.md](ARCHITECTURE.md).

## 5. Implementation

| Part | Main decisions |
|---|---|
| Frontend | Two React apps: customer and driver; restaurant and admin. Pages reload when a live event arrives and fall back to regular checking. |
| Backend | Thin routes, rules in services. Role filters are part of the database query. Prices are always calculated on the server. |
| Driver assignment | One atomic update reserves a driver, so two orders cannot take the same one. Failed steps are undone. |
| Data engineering | 29 quality rules. Bad orders go to quarantine with a rule number and are not silently repaired. Loading is one transaction. |
| Machine learning | Fixed random seed, split by time, a simple baseline for every supervised model, model chosen on validation data and reported on test data. |
| Generative AI | Facts first, wording second. Built-in answers when Gemini fails. |
| Cloud | One server described in a template, no SSH, secrets outside the code. |

**How the models work in the live application.** When a customer chooses a delivery area, the order gets an
estimated arrival time, a likely range and a late risk. The inputs are partly measured (weather, kitchen
load, drivers nearby) and partly estimated (distance, traffic). At delivery the real time is saved next to
the estimate, and an admin page compares them. Dispatch scores every driver who shared a location. See
[ARCHITECTURE.md, section 3](ARCHITECTURE.md#predicting-the-arrival-time).

## 6. Screenshots

These show generated demo data.

| | |
|---|---|
| ![Restaurant list](images/customer-home.jpg) Customer: restaurants | ![Order tracking](images/order-tracking.jpg) Customer: live tracking |
| ![Kitchen board](images/kitchen-board.jpg) Restaurant: kitchen board | ![Admin overview](images/admin-overview.jpg) Admin: overview |
| ![AI report](images/ai-report.jpg) Written report | <img src="images/driver-offer.jpg" alt="Delivery offer" width="240"> Driver: delivery offer |

## 7. Machine learning results

> **All numbers in this section come from simulated data.** They compare methods. They do not say how
> accurate the models would be in real life.

**Data:** 20,000 generated orders, 18,389 delivered. Split by time: 12,872 for training, 2,758 for
validation and 2,759 for testing.

### 7.1 Delivery time (regression)

| Method | Average error (MAE), min | RMSE, min | R² | Within 5 minutes |
|---|---:|---:|---:|---:|
| Always the median | 11.86 | 17.35 | -0.07 | 31.5% |
| Simple formula (the promised time) | 5.62 | 9.56 | 0.68 | **64.0%** |
| Ridge (linear) | 5.31 | 8.45 | 0.75 | 62.7% |
| Random Forest | 5.42 | 8.46 | 0.75 | 60.8% |
| **Histogram Gradient Boosting (used)** | **5.20** | **8.28** | **0.76** | 61.9% |

**Honest reading:** our model has the smallest average error, but only about 7% smaller than the simple
formula. The formula is slightly **better** at being within five minutes. The model helps mostly by
avoiding very large errors (lower RMSE). A plain linear model is almost as good.

The model also gives a range. The P10 to P90 range should contain 80% of deliveries; on test data it
contained 75%, so it is a little too narrow.

Distance matters most, then traffic, then cuisine.

### 7.2 Late delivery (classification)

Late means more than 5 minutes after the promised time. In the test data 23.6% of orders were late.

**When the order is placed:**

| Method | ROC-AUC | PR-AUC | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|
| Always "on time" | 0.500 | 0.236 | 0 | 0 | 0 |
| **Logistic Regression (used)** | **0.639** | 0.444 | 0.289 | 0.677 | **0.405** |
| Random Forest | 0.630 | **0.452** | 0.288 | 0.665 | 0.402 |
| Histogram Gradient Boosting | 0.619 | 0.449 | 0.246 | 0.906 | 0.387 |

**The simplest real model won** on validation data, so we use it. It is still weak: it finds about 68% of
late orders, but only 29% of its warnings are right. Its accuracy is 53%, lower than the 76% you would get
by always saying "on time". We therefore treat it as a hint, never as a decision. The reason is simple:
at this moment nobody knows the cooking time or the driver yet.

Confusion matrix on test data: 441 late orders found, 210 missed, 1,086 false warnings, 1,022 correctly
on time.

The model gives a **score, not a probability**. We trained it to treat late and on-time orders as equally
important, which raises all scores. A score of 40 does not mean that 40 of 100 such orders are late.

**When the food is ready and a driver is known,** a second model does much better: ROC-AUC 0.904,
precision 0.68, recall 0.71, accuracy 85%. We do **not** use it to choose drivers. It has only seen the
driver who was actually chosen, so it cannot fairly judge the others.

### 7.3 Demand hotspots (clustering)

K-Means on map positions, converted to kilometres. We tried 3 to 12 groups.

| | Groups chosen | Silhouette | On new data |
|---|---:|---:|---:|
| Delivery addresses | 5 | 0.48 | 0.47 |
| Restaurants | 8 | 0.78 | 0.78 |

The delivery groups are near Bellandur, Indiranagar, Jayanagar, Malleswaram and Whitefield. The high
restaurant score is partly expected, because there are only 24 fixed positions around eight zones. We
programmed the zones, so this is a check of the method and not a discovery about Bengaluru.

### 7.4 Unusual deliveries (anomaly detection)

An Isolation Forest looks at 11 values of a finished delivery. The simulator planted known faults, which we
used only for checking.

| Precision | Recall | F1 | ROC-AUC |
|---:|---:|---:|---:|
| 0.41 | 0.45 | 0.43 | 0.95 |

It finds all unusually large orders and most chains of rejections (10 of 13), but few kitchen delays (31%)
and few detours (20%). It ranks well but is not reliable enough to act alone. Results are for a person to
review.

### 7.5 Which dispatch rule is best?

We replayed the same simulated shifts with four rules, ten times each. Values are averages; ± is the
standard deviation between runs.

**Normal shift** (360 orders, 54 drivers)

| Rule | Average delivery, min | Late | Distance, km | Unevenness of work (Gini) |
|---|---:|---:|---:|---:|
| First come, first served | 69.7 ± 3.2 | 67.9% ± 2.3 | 5,152 | 0.056 |
| **Nearest driver** | **38.5** ± 1.7 | 6.1% ± 2.9 | **2,200** | 0.184 |
| Balanced workload | 38.6 ± 1.7 | 6.1% ± 2.5 | 2,218 | 0.127 |
| ML-assisted | 38.9 ± 1.7 | **5.2%** ± 3.3 | 2,725 | 0.197 |

**Busy shift** (460 orders, 40 drivers)

| Rule | Average delivery, min | Late | Distance, km |
|---|---:|---:|---:|
| First come, first served | 113.6 ± 8.7 | 89.4% ± 4.6 | 6,649 |
| **Nearest driver** | 73.5 ± 12.0 | 55.3% ± 12.4 | **5,128** |
| Balanced workload | 75.2 ± 12.6 | 56.2% ± 13.5 | 5,215 |
| ML-assisted | **73.3** ± 9.3 | **55.2%** ± 10.9 | 5,312 |

**Conclusion.** Every rule that considers distance is far better than first come, first served.
ML-assisted dispatch and the nearest-driver rule are about equal: the differences in time and lateness are
smaller than the variation between runs. ML-assisted dispatch cuts the driver's waiting time at the
restaurant from 6.6 to 2.0 minutes in a normal shift, but drivers travel about 24% further. If we had to
run a company tomorrow, the nearest-driver rule would be a sensible first choice, because it is simpler
and uses less fuel.

The simulated drivers never decline and roads never close.

### 7.6 Accuracy in the application

The model accuracy page keeps two groups apart: orders placed in the app, and generated demo orders. The
demo orders are simulated with the same rules as the training data, so the models **must** look good on
them. That is not evidence about real deliveries. Orders placed during our own tests are few and are
delivered in seconds, so their errors are not meaningful either.

### 7.7 pandas or Spark?

On 4.4 million taxi trips, pandas needed about 1.1 seconds and Spark about 3.2. One month fits in memory,
so Spark's extra coordination does not pay off. Spark is useful when data does not fit on one computer. We
did not test that case.

## 8. AI features

An assistant for all roles, written reports with PDF, dish descriptions, review summaries and an operations
briefing. Prompts, privacy and limits are in [AI.md](AI.md).

## 9. Data engineering

The pipeline reads MongoDB, Excel or CSV, removes personal data, applies the quality rules, builds eight
tables and writes them to files and PostgreSQL. On AWS it runs at 02:00 India time. A snapshot also goes to
S3, where a Lambda function cleans it.

## 10. Cloud deployment

One EC2 `t3.small` server runs all containers. Caddy provides HTTPS. Secrets are in Parameter Store, logs
and alarms in CloudWatch, and alarm emails go through SNS. There is a monthly budget alert. We chose one
small server because it is cheap and easy to explain. It is also a single point of failure.

## 11. Testing

Automated tests cover the backend, models, pipeline and dashboard logic, and GitHub runs them on every pull
request. Counts, commands and results are in [TESTING.md](TESTING.md).

In the final round, 169 backend tests, 26 dashboard tests and 1,754 end-to-end API checks passed. About 370
browser cases on the dashboard found no accessibility violations and no console errors. The errors found on
the way were fixed first. Open problems are listed in [TESTING.md](TESTING.md#known-open-problems).

## 12. Team

| Member | Role | Main area |
|---|---|---|
| Arpitha S Patil | Frontend, customer and driver | Customer app, tracking, driver screens |
| Abhishek Kumar A | Frontend, restaurant and admin | Kitchen board, dashboards, model and report pages |
| Nandana Umesh | Backend | FastAPI, login and roles, orders, live updates |
| Srivallaba Datta | Data engineer | Pipeline, quality rules, PostgreSQL, Spark, Lambda |
| Anusha B R | AI and ML | Data generator, models, simulator, AI layer |
| Sunil J | Cloud and integration | Docker, CI, AWS, integration and testing |

These are the roles in our proposal. The Git history shows who committed which files.

## 13. Limitations and next steps

1. Collect real deliveries, then train and test again. This matters more than a better algorithm.
2. Use exact addresses and live traffic instead of area centres and estimates.
3. Add managed backups and a second server before any real use.
4. Compare prompt versions on a fixed set of questions.
5. Add automated tests for the customer app, and test on real phones, Safari and Firefox.

## 14. Conclusion

We built and deployed a complete application that connects ordering, dispatch, data, machine learning and
generative AI. The most useful lesson was to compare every model with a simple method. Sometimes the model
was a little better, sometimes the simple method was just as good, and saying so is part of the result.
