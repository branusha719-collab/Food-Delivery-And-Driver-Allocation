# Database design

Foodgy uses two databases for two jobs.

| | MongoDB | PostgreSQL |
|---|---|---|
| Job | Runs the app | Answers analysis questions in SQL |
| Written by | The FastAPI backend | The ETL pipeline |
| Shape | Documents: an order contains its items | Flat tables, joined by keys |
| Personal data | Yes (name, email, address) | No names, emails or addresses. IDs remain. |
| If it stops | The app stops | The app keeps working |

Money is a whole number of paise in both databases (30900 means ₹309). The one exception is the menu
price in MongoDB, which is in rupees (309) and is converted when an order is priced. Times are UTC.

## 1. MongoDB (`food_delivery`)

```mermaid
erDiagram
    users ||--o{ orders : "places (customerId)"
    users |o--o{ orders : "delivers (driverId)"
    restaurants ||--o{ orders : receives
    restaurants |o--o{ users : "has staff"
    orders ||--o{ driver_assignments : "is offered in"
    users ||--o{ driver_assignments : "is offered"
    orders ||--o| reviews : has
    restaurants ||--o{ reviews : gets
    restaurants |o--o{ reports : "is about"
    restaurants ||--o{ uploaded_orders : "has history in"
    uploads ||--o{ uploaded_orders : contains
    users |o--o{ audit_logs : "acts in"

    users {
        ObjectId _id PK
        string name
        string email UK
        string password "bcrypt hash"
        string role
        ObjectId restaurantId FK "restaurant accounts"
        bool isActive
        bool isOnline "drivers"
        int currentWorkload "drivers"
    }
    restaurants {
        ObjectId _id PK
        int id UK "number in web address"
        string name
        string categories
        string rating
        array menu "embedded dishes"
        bool active
    }
    orders {
        ObjectId _id PK
        string customerId FK
        ObjectId restaurantId FK
        string driverId FK
        string status
        array items "embedded"
        int subtotal
        int deliveryFee
        int totalAmount
        array statusHistory "embedded"
        date createdAt
    }
    driver_assignments {
        ObjectId _id PK
        ObjectId orderId FK
        string driverId FK
        string status
        date assignedAt
        date respondedAt
    }
    reviews {
        ObjectId _id PK
        ObjectId orderId FK "one per order"
        ObjectId restaurantId FK
        string customerId FK
        int rating
        string comment
    }
    reports {
        ObjectId _id PK
        ObjectId restaurantId FK "empty for admin reports"
        string type
        string summary
        object figures
        string providerUsed
    }
    uploads {
        ObjectId _id PK
        string filename
        string dataset
        int rowsAccepted
        int rowsRejected
        array errors
    }
    uploaded_orders {
        ObjectId _id PK
        ObjectId restaurantId FK
        string orderId
        int totalPaise
        ObjectId uploadId FK
    }
    audit_logs {
        ObjectId _id PK
        date at
        string action
        ObjectId actorId FK
        string target
        string detail
    }
```

MongoDB does not enforce these links. The backend checks them.

### Collections

| Collection | One document is | Other fields |
|---|---|---|
| `users` | One account of any role | `createdAt`. Drivers: `isAvailable`, `vehicleType`, `rating`, `latitude`, `longitude`, `locationUpdatedAt`, `locationSource` (`gps` or `area`), `locationArea` |
| `restaurants` | One restaurant with its menu | `image`, `address`, `latitude`, `longitude`, `zone_id`, `deliveryTime`, `distance`, `badge`. Each dish: `id`, `name`, `price`, `description`, `image`, `dietary`, `available` |
| `orders` | One order | `deliveryAddress`, `driverAssignmentStatus`, `updatedAt`, `cancellationReason`, `cancelledBy`. Each item: `menuItemId`, `itemNameSnapshot`, `unitPrice`, `quantity`, `subtotal`. Each history entry: `status`, `by`, `at` |
| `driver_assignments` | One offer of an order to a driver | `assignedBy`, `decision` (scores and reason of the automatic choice), `reason`, `pickedUpAt`, `deliveredAt`, `updatedAt` |
| `dispatch_questions` | One question from a driver about a decision (at most one for each decision and driver) | `assignmentId`, `orderId`, `driverId`, `topic`, `note`, `status` (`OPEN`, `ANSWERED`), `reply`, `askedAt`, `repliedAt` |
| `reviews` | One review of a delivered order | `createdAt` |
| `reports` | One saved report | `title`, `periodStart`, `periodEnd`, `generatedAt`, `highlights`, `problems`, `recommendations` |
| `uploads` | One uploaded file and its result | `rowsTotal`, `duplicatesRemoved`, `createdAt` |
| `uploaded_orders` | One past order from an uploaded file, kept apart from live orders | `orderedAt`, `items`, `status`, `deliveryMinutes` |
| `audit_logs` | One recorded action | `actorName`, `actorRole` |

Generated demo documents in `users`, `orders`, `driver_assignments` and `reviews` also have
`demo: true`, so they can be removed safely.

### Prediction fields on an order

| Field | Meaning |
|---|---|
| `deliveryZone`, `deliveryLatitude`, `deliveryLongitude` | The area the customer chose, and its centre. Not the exact address. |
| `distanceKm`, `weatherCondition`, `rainIntensity`, `trafficMultiplier`, `restaurantActiveOrders`, `onlineDriversInZone` | The inputs of the models when the order was placed |
| `promisedEtaMinutes` | Time from the simple rule. "Late" means more than this plus 5 minutes. |
| `prediction` | Estimate, low and high value, late risk and level, model names, time, and `inputSources` (measured, estimated or assumed) |
| `actualMinutes`, `prediction.errorMinutes` | Filled in at delivery |

These fields are empty when no area was chosen.

### Why some data is embedded

- **Items are inside the order**, with the name and price at the time of ordering. If the restaurant
  changes a price tomorrow, yesterday's order stays correct.
- **The menu is inside the restaurant**, because the app always shows them together.
- **Offers are separate**, because one order can be offered to several drivers.

### Indexes

| Collection | Index | Reason |
|---|---|---|
| `users` | `email`, unique | No two accounts with one email |
| `restaurants` | `id`, unique (made by the seed script) | Look up by number |
| `reviews` | `orderId`, unique | One review per order |
| `uploaded_orders` | `restaurantId` + `orderId`, unique | Uploading a file twice makes no copies |
| `orders` | customer + time; restaurant + status + time; driver + status; time | Fast lists and analytics |
| `driver_assignments` | order + status; driver + time | Find open offers and driver history |
| `audit_logs`, `reports`, `uploads` | time (reports also by restaurant) | Newest first |

They are created when the backend starts (`fastapi-backend/main.py`).

## 2. PostgreSQL (`analytics`)

A **fact** table holds events, a **dim** table holds the things involved, and an **agg** table holds
ready-made totals. This is close to a star schema.

```mermaid
erDiagram
    dim_users ||--o{ fact_orders : "customer or driver"
    dim_restaurants ||--o{ fact_orders : receives
    dim_restaurants ||--o{ dim_menu_items : offers
    fact_orders ||--|{ fact_order_items : contains
    dim_menu_items ||--o{ fact_order_items : "is sold in"
    fact_orders ||--o{ fact_driver_assignments : "is offered in"
    fact_orders ||--o| fact_reviews : has
    dim_restaurants ||--o{ agg_daily_restaurant : "daily totals"

    dim_users {
        text user_id PK
        text role
        boolean is_active
        text vehicle_type
        double rating
    }
    dim_restaurants {
        text restaurant_id PK
        text name
        text cuisine
        double rating
        bigint menu_item_count
    }
    dim_menu_items {
        text restaurant_id PK
        text menu_item_id PK
        text name
        bigint price_minor
    }
    fact_orders {
        text order_id PK
        text customer_id FK
        text restaurant_id FK
        text driver_id FK
        text status
        bigint total_amount_minor
        timestamptz created_at
        date order_date_ist
        double prep_minutes
        double delivery_minutes
    }
    fact_order_items {
        text order_id PK
        bigint line_no PK
        text menu_item_id FK
        bigint quantity
        bigint line_subtotal_minor
    }
    fact_driver_assignments {
        text assignment_id PK
        text order_id FK
        text driver_id FK
        text status
        timestamptz responded_at
    }
    fact_reviews {
        text review_id PK
        text order_id FK
        bigint rating
        bigint comment_length
    }
    agg_daily_restaurant {
        date order_date_ist PK
        text restaurant_id PK
        bigint orders
        bigint delivered_revenue_minor
        double avg_delivery_minutes
    }
```

The ninth table, `data_quality_log`, stands alone. It gets one row per pipeline run: orders read, loaded
and quarantined, number of errors and warnings, and the rules that fired (as JSON).

The diagram shows the main columns. The
[data dictionary](../data-engineering/docs/DATA_DICTIONARY.md) lists every column and quality rule. It is
generated from `data-engineering/pipeline/schema.py`.

**Keys.** Primary keys are real constraints. The links marked FK are logical: the pipeline checks them
with quality rules and does not create foreign-key constraints.

**Loading.** Each run replaces the eight data tables inside one transaction. Readers see all of the old
data or all of the new data, and running twice does not double anything.

**Example questions** are in `data-engineering/sql/examples.sql`: top restaurants, busy hours, time per
step, best-selling dish (window function), and delivery time against rating.

```bash
docker compose run --rm etl
docker compose exec postgres psql -U app -d analytics -f /sql/examples.sql
```
