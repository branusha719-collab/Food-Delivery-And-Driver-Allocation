"""One place that defines every output table.

transform.py uses it to order and type the columns, load_postgres.py to create the SQL tables,
and dictionary.py turns it into docs/DATA_DICTIONARY.md, so the documentation cannot drift.

"key" is the primary key: the column(s) that identify exactly one row.

Column types: str, int, float, bool, time (UTC timestamp), date (YYYY-MM-DD text).
"""

MONEY = "Integer minor units (hundredths). Divide by 100 to display."

TABLES = {
    "fact_orders": {
        "key": ["order_id"],
        "grain": "One row per order that passed quality checks.",
        "source": "orders",
        "columns": [
            ("order_id", "str", "Order ID (MongoDB _id). Primary key."),
            ("customer_id", "str", "Account that placed the order. Joins dim_users.user_id."),
            ("restaurant_id", "str", "Joins dim_restaurants.restaurant_id."),
            ("driver_id", "str", "Assigned driver, empty if none. Joins dim_users.user_id."),
            ("status", "str", "Current order status."),
            ("item_count", "int", "Total units ordered (sum of quantities)."),
            ("subtotal_minor", "int", "Food total. " + MONEY),
            ("delivery_fee_minor", "int", "Delivery fee. " + MONEY),
            ("total_amount_minor", "int", "subtotal + delivery fee. " + MONEY),
            ("created_at", "time", "When the order was placed."),
            ("accepted_at", "time", "First time the restaurant accepted. Needs status history (fastapi-backend)."),
            ("ready_at", "time", "First time the food was marked ready. Needs status history (fastapi-backend)."),
            ("assigned_at", "time", "Latest driver assignment. Needs status history (fastapi-backend)."),
            ("picked_up_at", "time", "When the driver picked up. Needs status history (fastapi-backend)."),
            ("delivered_at", "time", "When delivered. Without history (Node) this is the last update time."),
            ("order_date_ist", "date", "Calendar date in India time when placed."),
            ("order_hour_ist", "int", "Hour 0-23 in India time when placed."),
            ("prep_minutes", "float", "accepted_at to ready_at."),
            ("delivery_minutes", "float", "created_at to delivered_at."),
        ],
    },
    "fact_order_items": {
        "key": ["order_id", "line_no"],
        "grain": "One row per line item of a clean order.",
        "source": "orders.items[]",
        "columns": [
            ("order_id", "str", "Joins fact_orders.order_id."),
            ("line_no", "int", "Position of the line in the order, starting at 1."),
            ("restaurant_id", "str", "Joins dim_restaurants.restaurant_id."),
            ("menu_item_id", "str", "Menu item ID. Unique only together with restaurant_id."),
            ("item_name", "str", "Name copied at order time."),
            ("unit_price_minor", "int", "Price at order time. " + MONEY),
            ("quantity", "int", "Units, 1 to 50."),
            ("line_subtotal_minor", "int", "unit price x quantity. " + MONEY),
        ],
    },
    "dim_restaurants": {
        "key": ["restaurant_id"],
        "grain": "One row per restaurant.",
        "source": "restaurants",
        "columns": [
            ("restaurant_id", "str", "MongoDB _id. Primary key."),
            ("restaurant_number", "int", "Numeric `id`. fastapi-backend only."),
            ("name", "str", "Restaurant name."),
            ("cuisine", "str", "First entry of the categories text. fastapi-backend only."),
            ("rating", "float", "Stored rating (text in the source, converted to a number)."),
            ("is_active", "bool", "False when deactivated. Missing in source means true."),
            ("latitude", "float", "Empty when the source has none."),
            ("longitude", "float", "Empty when the source has none."),
            ("menu_item_count", "int", "Number of menu items."),
        ],
    },
    "dim_menu_items": {
        "key": ["restaurant_id", "menu_item_id"],
        "grain": "One row per menu item per restaurant.",
        "source": "restaurants.menu[] (FastAPI) or menuitems (Node)",
        "columns": [
            ("restaurant_id", "str", "Part of the primary key."),
            ("menu_item_id", "str", "Part of the primary key."),
            ("name", "str", "Item name."),
            ("category", "str", "For example Biryani. Node backend only."),
            ("price_minor", "int", "Current menu price. " + MONEY),
            ("is_available", "bool", "Missing in source means true."),
            ("dietary", "str", "For example Veg or Non-Veg. fastapi-backend only."),
        ],
    },
    "dim_users": {
        "key": ["user_id"],
        "grain": "One row per account. Name, email and password are never extracted.",
        "source": "users, plus drivers (Node)",
        "columns": [
            ("user_id", "str", "Primary key. For Node allocation drivers this is driverId."),
            ("role", "str", "customer, restaurant, driver or admin."),
            ("is_active", "bool", "False when deactivated."),
            ("vehicle_type", "str", "Drivers only: BIKE, SCOOTER or CAR."),
            ("rating", "float", "Drivers only."),
            ("is_online", "bool", "Drivers only, at extraction time."),
            ("current_workload", "int", "Drivers only, open orders at extraction time."),
            ("created_at", "time", "Account creation time, empty for some script-made accounts."),
        ],
    },
    "fact_driver_assignments": {
        "key": ["assignment_id"],
        "grain": "One row per time an order was offered to a driver.",
        "source": "driver_assignments",
        "columns": [
            ("assignment_id", "str", "Primary key."),
            ("order_id", "str", "Joins fact_orders.order_id."),
            ("driver_id", "str", "Joins dim_users.user_id."),
            ("status", "str", "PENDING, ACCEPTED, PICKED_UP, DELIVERED, REJECTED, RELEASED or CANCELLED."),
            ("assigned_at", "time", "When offered."),
            ("responded_at", "time", "When accepted or rejected."),
            ("picked_up_at", "time", "When picked up."),
            ("delivered_at", "time", "When delivered."),
        ],
    },
    "fact_reviews": {
        "key": ["review_id"],
        "grain": "One row per review. The comment text is not stored.",
        "source": "reviews",
        "columns": [
            ("review_id", "str", "Primary key."),
            ("order_id", "str", "Joins fact_orders.order_id."),
            ("restaurant_id", "str", "Joins dim_restaurants.restaurant_id."),
            ("customer_id", "str", "Joins dim_users.user_id."),
            ("rating", "int", "1 to 5."),
            ("comment_length", "int", "Characters in the comment."),
            ("created_at", "time", "When the review was written."),
        ],
    },
    "agg_daily_restaurant": {
        "key": ["order_date_ist", "restaurant_id"],
        "grain": "One row per restaurant per India-time day.",
        "source": "fact_orders",
        "columns": [
            ("order_date_ist", "date", "Day the orders were placed."),
            ("restaurant_id", "str", "Joins dim_restaurants.restaurant_id."),
            ("orders", "int", "All orders."),
            ("delivered_orders", "int", "Orders with status DELIVERED."),
            ("cancelled_orders", "int", "Orders with status CANCELLED."),
            ("rejected_orders", "int", "Orders with status REJECTED."),
            ("delivered_revenue_minor", "int", "total_amount of delivered orders. " + MONEY),
            ("avg_delivery_minutes", "float", "Mean delivery_minutes of delivered orders."),
        ],
    },
}
