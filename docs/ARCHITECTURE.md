# System architecture

Everything here describes what is in the repository. For changes from the original plan, see
[DIFFERENCES_FROM_PROPOSAL.md](DIFFERENCES_FROM_PROPOSAL.md).

## 1. Components

```mermaid
flowchart TB
    subgraph clients["Browsers"]
        CA["Customer and driver app<br/>React"]
        DA["Restaurant and admin dashboard<br/>React"]
    end
    NG["Nginx<br/>serves both apps, forwards API calls"]
    API["FastAPI backend<br/>orders, users, dispatch, analytics, reports"]
    ML["Saved scikit-learn models<br/>loaded inside the backend"]
    WE["Open-Meteo<br/>weather, no key"]
    MG[("MongoDB<br/>live data")]
    GM["Google Gemini<br/>optional"]
    ETL["ETL pipeline<br/>pandas"]
    PG[("PostgreSQL<br/>clean tables for SQL")]
    S3["S3 and Lambda<br/>snapshots and clean files"]

    CA --> NG
    DA --> NG
    NG --> API
    API --> ML
    API --> MG
    API -->|"masked facts only"| GM
    API --> WE
    MG --> ETL
    ETL --> PG
    ETL -->|"nightly snapshot"| S3
```

| Component | Technology | Folder | Job |
|---|---|---|---|
| Customer and driver app | React 18, Vite, React Router | `frontend/` | Browse, order, track, chat; driver screens under `/driver` |
| Dashboard | React 18, Vite, Recharts, Axios | `frontend/dashboard/` | Kitchen board, menu, analytics, reports, admin tools |
| Web server | Nginx | `frontend/nginx/` | Port 8080 for the customer app, 8081 for the dashboard; forwards `/api/`, `/restaurants/` and `/ws/` |
| Backend | Python 3.12, FastAPI, PyMongo | `fastapi-backend/` | All business rules and the API |
| Machine learning | scikit-learn, joblib | `fastapi-backend/app/ml/` | Training, prediction, dispatch, simulator |
| Generative AI | Gemini over HTTPS, with a built-in fallback | `fastapi-backend/app/ml/genai/` | Assistant, reports, briefing, drafts |
| Live database | MongoDB 8.0 | Compose service `mongo` | Users, menus, orders |
| Analysis database | PostgreSQL 17 | Compose service `postgres` | Clean tables for SQL questions |
| Data pipeline | pandas, PySpark, AWS Lambda | `data-engineering/` | Extract, check, transform, load |

Two points that are easy to get wrong:

- **The app does not read PostgreSQL.** Dashboards and reports are calculated from MongoDB.
  PostgreSQL is for analysis in SQL.
- **`backend/` is the old Node.js mini project.** It is not built, not started and not deployed.

## 2. How the backend is organised

| Layer | Folder | Example |
|---|---|---|
| Routes: address, role check, response | `app/routes/` | `orders.py` |
| Schemas: check the input | `app/schemas/` | `order.py` |
| Services: business rules | `app/services/` | `order_service.py`, `driver_service.py` |
| Machine learning and AI | `app/ml/` | `inference.py`, `genai/assistant.py` |
| Scripts: accounts, sample data, training | `app/scripts/` | `create_user.py` |

| API group | Address | Main users |
|---|---|---|
| Authentication | `/api/auth/register`, `/login`, `/me` | Everyone |
| Users | `/api/users` | Admin; `/me` for everyone |
| Records | `/api/records/...` (restaurants, menu items, drivers, reviews) | By role |
| Orders | `/api/orders` | By role |
| Drivers | `/api/drivers/...` | Driver |
| Analytics | `/api/analytics/overview` | Restaurant, admin |
| Reports | `/api/reports` and `/api/reports/{id}/pdf` | Restaurant, admin |
| Data upload | `/api/data/upload` | Admin |
| Machine learning | `/api/ml/...` | By role |
| Generative AI | `/api/genai/...` | By role |
| Simulation | `/api/simulation/...` | Admin |
| Audit log | `/api/admin/audit-logs` | Admin |

## 3. What happens when a customer orders

```mermaid
sequenceDiagram
    actor C as Customer
    actor R as Restaurant
    actor D as Driver
    participant A as FastAPI
    participant M as MongoDB
    C->>A: Place order (dish IDs, quantities, address)
    A->>M: Read menu prices
    Note over A: Estimate arrival time and late risk
    A->>M: Save order as PLACED with the estimate
    A-->>R: Live event
    R->>A: Accept, start preparing, mark ready
    A->>M: Save each status with its time
    A-->>C: Live event for each change
    Note over A: READY starts driver selection
    A->>M: Find online drivers with no active order
    A->>M: Reserve the driver, then the order
    A-->>D: Live event with the offer
    D->>A: Accept
    D->>A: Picked up, then delivered
    A->>M: Save, then free the driver
    A-->>C: Live event, order delivered
```

Three details matter:

1. **Prices come from the database.** The browser sends only dish IDs and quantities. Money is stored
   as whole paise, so there are no rounding errors.
2. **Two requests cannot take the same driver.** The driver is reserved with one atomic MongoDB
   update that succeeds only while the driver is free. If a later step fails, the reservation is
   undone.
3. **Nobody is forgotten.** If a driver declines, that driver is skipped and the order is offered to
   another. If nobody is free, the order waits in `READY` and is tried again when a driver comes
   online, finishes a delivery or is released.

### Choosing the driver

`ALLOCATION_STRATEGY` selects the rule. Docker Compose sets `ml_dispatch`.

| Value | Rule |
|---|---|
| `fifo` | The first eligible driver in the list |
| `nearest` | The shortest distance to the restaurant |
| `workload_balanced` | Distance, current workload and rating |
| `ml_dispatch` | Lowest cost, using estimated travel time, late risk, workload, distance to a demand hub and rating |

All except `fifo` prefer a recent driver location (at most 5 minutes old) and the restaurant's
coordinates. If nobody shared a location, or something else needed is missing, or a model cannot be loaded, `ml_dispatch` and `nearest`
use `fifo`, so an order is never stuck because of machine learning.

For `ml_dispatch`, the score of every driver considered and a short explanation are saved with the offer.
The explanation also appears in the audit log, for example "Best score of 3: ... 1.2 km (5 min) from the
restaurant".

A driver shares a location from the device, or chooses one of the eight delivery areas. A chosen area
counts as its centre point.

### Predicting the arrival time

```mermaid
flowchart LR
    O["Order with a<br/>delivery area"] --> F["Collect inputs"]
    W["Open-Meteo<br/>current weather"] --> F
    K["Kitchen load and<br/>online drivers"] --> F
    F --> P["ETA and late-risk<br/>models"]
    P --> S["Saved on the order"]
    S --> D["At delivery: save the<br/>real time and the error"]
    D --> A["Model accuracy page"]
```

| Input | Where it comes from |
|---|---|
| Distance | **Estimated:** straight line from the restaurant to the centre of the area, times 1.325 for roads |
| Weather | **Measured** by Open-Meteo, kept for 10 minutes. If it does not answer in time (0.3 seconds for an order, 1.5 for the checkout estimate), clear weather is **assumed**, and the order says so. |
| Traffic | **Estimated** from the hour, weekday, zone and rain. We have no live traffic data. |
| Kitchen load | **Measured:** orders at this restaurant in the last 25 minutes |
| Drivers nearby | **Measured:** online drivers with a recent location in the restaurant's zone |

The order stores which inputs were measured, estimated or assumed. Only fixed area centres are sent to
Open-Meteo, never anything about a customer. If no area is chosen or a model fails, the order is accepted
without an estimate.

## 4. Live updates

```mermaid
flowchart LR
    CH["An order changes"] --> API["FastAPI"]
    API --> Q{"May this user<br/>see the order?"}
    Q -->|yes| EV["Send a small event<br/>order ID and status"]
    Q -->|no| X["Send nothing"]
    EV --> PG["Page reloads the order<br/>through the normal API"]
```

- Each signed-in page opens a WebSocket to `/ws/updates`. The server checks the login token first.
- Before every event the server reads the account again, so a blocked user stops receiving at once.
- The event holds only IDs and status. Details are loaded through the API, which checks the role again.
- If the connection drops, the customer app checks every 15 seconds and the kitchen board every
  10 seconds.
- Connections are kept in the memory of one backend process. This is why we run **one** worker.
  Several servers would need a shared message service such as Redis.

## 5. Data flow

```mermaid
flowchart LR
    MG[("MongoDB")] --> EX["Extract<br/>drop personal data"]
    XL["Excel or CSV"] --> EX
    EX --> QC{"Quality rules"}
    QC -->|bad order| QU["Quarantine file"]
    QC -->|good| TR["Transform<br/>flat tables"]
    TR --> PG[("PostgreSQL")]
    TR --> FI["Parquet and CSV files"]
    QC --> RP["Quality report"]
```

Tables and rules: [DATABASE.md](DATABASE.md) and the
[data dictionary](../data-engineering/docs/DATA_DICTIONARY.md).

The admin's **Data upload** page is a separate, smaller path. It checks a file with pandas and saves the
good rows directly in MongoDB. It does not send the file to S3.

## 6. Deployment on AWS

```mermaid
flowchart TB
    U["Browser"] -->|"HTTPS 443"| CD
    subgraph aws["AWS, Mumbai region"]
        subgraph ec2["EC2 t3.small with Docker Compose"]
            CD["Caddy<br/>HTTPS certificate"] --> WEB["web<br/>Nginx and React"]
            WEB --> API["api<br/>FastAPI and models"]
            API --> MG[("mongo")]
            JOB["Nightly job<br/>02:00 India time"]
            PG[("postgres")]
            MG --> JOB
            JOB --> PG
        end
        SSM["Parameter Store<br/>secrets"] --> ec2
        JOB -->|"snapshot"| RAW["S3 raw/"]
        RAW -->|"file arrives"| LB["Lambda<br/>check and clean"]
        LB --> PRO["S3 processed/"]
        ec2 -->|"logs"| CW["CloudWatch<br/>logs, dashboard, alarms"]
        CW --> SNS["SNS<br/>alarm email"]
        BG["AWS Budgets<br/>monthly alert"]
    end
    API -->|"HTTPS"| GM["Google Gemini and<br/>Open-Meteo weather"]
```

| Service | What we use it for |
|---|---|
| EC2 `t3.small` | One server runs all containers. Fixed address (Elastic IP), encrypted 20 GB disk, 2 GB swap. |
| Caddy (container, not an AWS service) | Gets and renews the HTTPS certificate. The host name comes from `sslip.io`. |
| Systems Manager Parameter Store | Passwords and keys as encrypted values under `/foodgy/` |
| Session Manager | Terminal access. There is no open SSH port. |
| S3 | `raw/` holds snapshots, `processed/` holds clean files. Public access is blocked. |
| Lambda | Starts when a `.json` file arrives in `raw/`; runs the same checks and transformation as the pipeline |
| CloudWatch | Container logs for 7 days, a dashboard, two alarms |
| SNS | Sends the alarms by email |
| IAM | The server may only write its logs, read `/foodgy/` parameters, add files to `raw/` and use Session Manager |
| AWS Budgets | Monthly cost alert. Set in the AWS console, so it is not in our template. |

**Not used:** RDS and CloudFront. PostgreSQL runs in a container, and Caddy provides HTTPS.

**Alarms:** more than 5 failed requests (HTTP 5xx) in 5 minutes, or the server's status check failing
for 3 minutes.

The server is described in `deploy/aws/template.yaml` and the Lambda in
`data-engineering/lambdas/template.yaml`. Steps are in the [AWS guide](../deploy/aws/README.md).

### Updating the live site

GitHub Actions tests every pull request. After a merge to `main` it also publishes the `api` and `web`
images to GitHub's container registry. The live server does **not** use those images: a team member runs
`sudo foodgy-deploy <branch>` on the server, which downloads the code, reads the secrets and builds
there. Deployment is therefore a deliberate manual step.

### Protection against guessing passwords

Nginx allows 10 login or sign-up attempts a minute from one address, after a first burst of 10. More
attempts get HTTP 429 with a clear message.

## 7. Known limits

- One server: if it stops, the site stops.
- Both databases are on that server's disk. The S3 snapshot leaves out personal data, so it is
  **not** a full backup.
- When the database stops, the API needs about 29 seconds to report it.
- Sending the same new order twice through the API makes two orders.
- PDF reports show letters outside the Latin alphabet as `?`.
- Login tokens cannot be cancelled one by one. Blocking the account works immediately.
- The WebSocket address contains the login token, so Nginx and Uvicorn are set not to log it.
