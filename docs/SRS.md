# Software Requirement Specification

This document says what Foodgy must do, for whom, and what it needs to run.
The **Status** column is honest: *Done* means the feature is in the code, *Partly* means some of it is
missing, and the note says what. Planned features that were dropped are listed in
[DIFFERENCES_FROM_PROPOSAL.md](DIFFERENCES_FROM_PROPOSAL.md).

## 1. Purpose and scope

Foodgy is a web platform for ordering food and allocating drivers. Customers order, restaurants cook,
the system chooses a driver, and an administrator watches the whole operation. Data engineering,
machine learning and generative AI are part of the same application.

**Problem.** A delivery time depends on distance, cooking time, traffic, weather and driver
availability. Simple dispatch rules ignore most of these. Restaurants and administrators also have no
easy way to see why orders are late.

**Out of scope:** real payments (the customer pays the driver on delivery), native mobile apps, and
real customer data. The people and orders in the demo database are generated.

## 2. User roles

| Role | How the account is made | What the role may see |
|---|---|---|
| Customer | Registers in the app | Own orders and reviews, all open restaurants |
| Restaurant | Created by an administrator, linked to one restaurant | That restaurant's orders, menu, analytics and reports |
| Driver | Created by an administrator | Orders assigned to that driver |
| Admin | Created by an administrator or by script | Everything, except passwords |

Registration always creates a customer. Nobody can choose a stronger role when registering.

## 3. Functional requirements

### 3.1 Everyone

| ID | Requirement | Status |
|---|---|---|
| F1 | Sign in with email and password, receive a token that lasts 60 minutes | Done |
| F2 | Reach only the data allowed for the role; the server checks this on every protected request | Done |
| F3 | Get live order updates without reloading the page | Done |
| F4 | Ask the assistant a question in plain language | Done in the customer app and the dashboard |

### 3.2 Customer

| ID | Requirement | Status |
|---|---|---|
| F10 | Browse 24 sample restaurants; search and filter | Done |
| F11 | Add dishes to a cart and change quantities | Done. No custom options per dish. |
| F12 | Place an order for a delivery address and one of eight areas, or "Somewhere else". The server sets all prices. | Done |
| F13 | See an estimated arrival range at checkout and while tracking, and follow seven steps with times | Done, when one of the eight areas is chosen |
| F14 | Cancel before cooking starts | Done |
| F15 | Rate a delivered order from 1 to 5 stars, once | Done. The API also accepts a comment; the screen sends stars only. |
| F16 | See past orders and order again | Done |

### 3.3 Restaurant

| ID | Requirement | Status |
|---|---|---|
| F20 | See new orders on a board; accept, reject, start preparing, mark ready | Done |
| F21 | Create, read, update and delete menu items | Done |
| F22 | Have a draft dish description written by AI and edit it before saving | Done |
| F23 | See sales, busy hours, best sellers and average delivery time for 7, 30 or 90 days | Done |
| F24 | Get a written summary of customer reviews | Done |
| F25 | Create daily and weekly reports and download them as PDF | Done |

### 3.4 Driver

| ID | Requirement | Status |
|---|---|---|
| F30 | Go online and offline; share the device's location or choose an area | Done |
| F31 | Accept or decline an offered delivery | Done |
| F32 | Mark an order picked up and delivered | Done |
| F33 | Open directions in Google Maps | Done, as a link. There is no map inside the app. |
| F34 | See the deliveries completed today | Done. Earnings are not calculated. |

### 3.5 Administrator

| ID | Requirement | Status |
|---|---|---|
| F40 | See sales, busy hours, top restaurants, top drivers and orders by stage | Done |
| F41 | Manage users and drivers; block and unblock accounts | Done |
| F42 | Filter all orders and export them as CSV | Done |
| F43 | Upload menu items or past orders from CSV or Excel, with a message for every bad row | Done |
| F44 | See demand hotspots, check late risk, score a delivery for anomalies, see model status and accuracy | Done |
| F45 | Compare four dispatch strategies in a simulator | Done |
| F46 | Generate an AI operations briefing and reports | Done |
| F47 | Search an audit log of who did what | Done |

### 3.6 The system itself

| ID | Requirement | Status |
|---|---|---|
| F50 | Offer a ready order to one eligible driver; if declined, offer it to another | Done |
| F51 | Try waiting orders again when a driver becomes free or comes online | Done |
| F52 | Predict delivery time and late risk, and save both on the order | Done. See [FINAL_REPORT.md](FINAL_REPORT.md#7-machine-learning-results). |
| F54 | Save the real delivery time and compare it with the prediction | Done, on the Models page |
| F53 | Copy clean data into PostgreSQL and S3 every night | Done on the server, by a scheduled script |

## 4. Order rules

```mermaid
stateDiagram-v2
    [*] --> PLACED
    PLACED --> RESTAURANT_ACCEPTED: restaurant accepts
    PLACED --> REJECTED: restaurant rejects
    RESTAURANT_ACCEPTED --> PREPARING: cooking starts
    PREPARING --> READY: food is ready
    READY --> DRIVER_ASSIGNED: system or admin assigns
    DRIVER_ASSIGNED --> READY: driver declines or goes offline
    DRIVER_ASSIGNED --> PICKED_UP: driver collects
    PICKED_UP --> DELIVERED: driver hands over
    DELIVERED --> [*]
    REJECTED --> [*]
```

- A customer may cancel in `PLACED` or `RESTAURANT_ACCEPTED`. An admin may cancel until pickup.
  A cancelled order becomes `CANCELLED`.
- A driver must accept the offer before marking it picked up.
- A driver has at most one active order (`MAX_ACTIVE_ORDERS_PER_DRIVER`, default 1).
- Any other move is refused with HTTP 409. The rules are in
  `fastapi-backend/app/utils/order_status.py`.

## 5. Non-functional requirements

| Area | Requirement | How it is met | Evidence |
|---|---|---|---|
| Security | No plain passwords | bcrypt hashes, 8 to 72 characters | `services/auth_service.py` |
| Security | Passwords cannot be guessed quickly | 10 login attempts a minute per address | `frontend/nginx/` |
| Security | Role check on every protected route | `require_roles` dependency | `dependencies/auth.py`, API tests |
| Security | Other people's orders look like missing ones | Queries include the role filter | `order_service.get_order` |
| Security | Databases are not public | No published ports in Compose; only 80 and 443 open on AWS | `docker-compose.yml`, `deploy/aws/template.yaml` |
| Privacy | No names, emails, phones or addresses sent to the language model | Sensitive fields removed and text masked | [AI.md](AI.md#5-privacy) |
| Reliability | Ordering works without Gemini, the ML models or PostgreSQL | Built-in answers; first-come-first-served dispatch; the app does not use PostgreSQL | AI and dispatch tests |
| Performance | Prediction in under 1 second | Models are loaded once at start | Model time for ETA and risk together was about 0.05 s on a laptop. Not measured separately over HTTP. |
| Performance | Status changes reach clients within 2 seconds | WebSocket event, then the page reloads the order | Delivery of updates is tested. The delay was not measured. |
| Usability | Works on phones and desktops; shows loading and error states | Responsive React pages | Dashboard: about 370 browser cases at 6 widths, see [TESTING.md](TESTING.md#5-results-of-the-current-qa-round) |
| Maintainability | One command to start; automatic checks | Docker Compose; GitHub Actions | `docker-compose.yml`, `.github/workflows/ci.yml` |

## 6. System requirements

| To do this | You need |
|---|---|
| Use the app | A current browser and internet access (restaurant and dish photos come from other sites) |
| Run everything on a laptop | Docker Desktop with Compose, Git, about 4 GB of free memory (our estimate) |
| Run backend tests | Python 3.12 |
| Build the frontends without Docker | Node.js 22 |
| Run the PySpark job without Docker | Java 17 or 21 |
| Host it as we do | One AWS `t3.small` server (2 GB memory, plus 2 GB swap), 20 GB disk |
| Real AI wording | A Gemini API key. Without one, built-in answers are used. |

## 7. Interfaces

| Interface | Address |
|---|---|
| REST API | `/api/...`, JSON. Answers have `success`, `message` and `data`; errors add `errorCode`. |
| Live updates | `/ws/updates` and `/ws/orders/{order_id}` (WebSocket) |
| API documentation | `/docs` on the FastAPI service. Nginx does not publish it, so open it when running the backend directly. |
| Gemini | HTTPS request from the backend only |
| Open-Meteo | HTTPS request from the backend for the current weather, no key |
