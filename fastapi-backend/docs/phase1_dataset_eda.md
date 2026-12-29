# Phase 1 Dataset, Exploratory Data Analysis & Feature Contract

> **Data Source:** `synthetic_bangalore_v1` (Synthetic Bangalore delivery dataset; strictly separate from real MongoDB production logs).

## 1. Dataset Overview & Status Breakdown
- **Total generated orders:** 20,000
- **Completed (`DELIVERED`) orders:** 18,389
- **Unique restaurants (from `data/restaurants.json`):** 24
- **Unique synthetic drivers:** 120
- **Time span (UTC):** `2026-10-24T18:43:41+00:00` to `2026-12-23T18:11:52+00:00`
- **Late-delivery rate (`total_delivery_min > promised_eta_min + 5`):** 23.40%
- **Injected evaluation anomaly rate:** 3.37%

### Order Status Counts
| Status | Count |
|---|---|
| `DELIVERED` | 18,389 |
| `CANCELLED` | 1,072 |
| `REJECTED` | 539 |

## 2. Data Validation Summary
- **Validation passed:** `True`
- **Duplicate `order_id`s:** 0
- **Missing required columns:** 0
- **Null violations:** `{}`
- **Bangalore geo-bounds violations:** 0
- **Non-monotonic lifecycle timestamps:** 0
- **Non-positive duration/distance rows:** 0
- **Chronological ordering violation:** `False`

## 3. Chronological Train / Validation / Test Splits
Strict time-based splits on `placed_at` (70% / 15% / 15%) prevent future leakage:

| Split | Rows | Start (UTC) | End (UTC) | Mean ETA (min) | Late Rate | Anomaly Rate |
|---|---|---|---|---|---|---|
| `train` | 12,872 | `2026-10-24T18:43:41+00:00` | `2026-12-05T14:00:42+00:00` | 47.58 | 23.10% | 3.25% |
| `val` | 2,758 | `2026-12-05T14:01:37+00:00` | `2026-12-14T14:21:13+00:00` | 48.17 | 24.58% | 3.92% |
| `test` | 2,759 | `2026-12-14T14:22:29+00:00` | `2026-12-23T18:11:52+00:00` | 48.20 | 23.60% | 3.37% |

## 4. Numeric Feature & Duration Distributions (`DELIVERED`)
| Column | Mean | Std | Min | P50 (Median) | P95 | Max |
|---|---|---|---|---|---|---|
| `distance_km` | 3.73 | 3.16 | 0.40 | 2.73 | 11.77 | 14.00 |
| `driver_to_restaurant_km` | 1.54 | 0.72 | 0.30 | 1.54 | 2.68 | 5.70 |
| `item_count` | 2.54 | 1.70 | 1.00 | 2.00 | 5.00 | 24.00 |
| `subtotal_paise` | 5798.54 | 4176.91 | 1099.00 | 4898.00 | 12894.00 | 52093.00 |
| `promised_eta_min` | 45.55 | 12.15 | 22.60 | 42.70 | 75.00 | 75.00 |
| `prep_duration_min` | 16.62 | 6.34 | 4.00 | 16.31 | 23.54 | 79.18 |
| `dispatch_wait_min` | 2.61 | 1.97 | 0.80 | 1.99 | 5.85 | 26.52 |
| `pickup_travel_min` | 8.35 | 3.38 | 1.90 | 8.06 | 14.32 | 22.07 |
| `last_mile_min` | 18.42 | 14.02 | 3.00 | 13.97 | 50.53 | 118.00 |
| `total_delivery_min` | 47.76 | 16.33 | 16.49 | 43.93 | 81.88 | 160.87 |
| `effective_speed_kmh` | 11.63 | 3.14 | 0.52 | 11.47 | 17.03 | 26.40 |

## 5. Zone, Weather, Vehicle & Anomaly Distributions
- **Delivery Zones:** {'BLR_IND': 2514, 'BLR_CBD': 2444, 'BLR_KOR': 2422, 'BLR_HSR': 2352, 'BLR_WHT': 2287, 'BLR_BLD': 2248, 'BLR_JAY': 2127, 'BLR_MAL': 1995}
- **Weather Regimes:** {'CLEAR': 10150, 'CLOUDY': 4372, 'LIGHT_RAIN': 2833, 'HEAVY_RAIN': 1034}
- **Driver Vehicles:** {'BIKE': 9836, 'SCOOTER': 7263, 'CAR': 1290}
- **Anomaly Types (Eval-Only Labels):** {'NONE': 17770, 'KITCHEN_STALL': 203, 'ROUTE_DETOUR': 202, 'REJECTION_CASCADE': 129, 'ORDER_OUTLIER': 85}

## 6. Documented Feature & Target Contracts
### Scenario A: Order-Placement ETA Regression (`PLACED`, `total_delivery_min`)
- **Target:** `total_delivery_min` (continuous minutes from `PLACED` to `DELIVERED`)
- **Numeric features (15):** `['distance_km', 'item_count', 'unique_item_count', 'subtotal_paise', 'restaurant_rating', 'restaurant_active_orders', 'online_drivers_in_zone', 'hour_sin', 'hour_cos', 'dow_sin', 'dow_cos', 'is_weekend', 'is_peak_hour', 'rain_intensity', 'traffic_multiplier']`
- **Categorical features (4):** `['cuisine_primary', 'restaurant_zone', 'delivery_zone', 'weather_condition']`
- **Excluded (leakage):** all driver-specific fields (`driver_*`, `vehicle_type`), `prep_duration_min`, `rejection_count`, `promised_eta_min`, and all post-event timestamps/durations.

### Scenario B: Post-Preparation / Dispatch Late-Delivery Risk (`READY`, `is_late`)
- **Target:** `is_late` (`1` if `total_delivery_min > promised_eta_min + 5.0` else `0`)
- **Numeric features (19):** `['distance_km', 'item_count', 'unique_item_count', 'subtotal_paise', 'restaurant_rating', 'restaurant_active_orders', 'online_drivers_in_zone', 'hour_sin', 'hour_cos', 'dow_sin', 'dow_cos', 'is_weekend', 'is_peak_hour', 'rain_intensity', 'traffic_multiplier', 'prep_duration_min', 'driver_to_restaurant_km', 'driver_rating', 'driver_active_workload']`
- **Categorical features (5):** `['cuisine_primary', 'restaurant_zone', 'delivery_zone', 'weather_condition', 'vehicle_type']`
- **Excluded (leakage):** future `rejection_count`, `promised_eta_min`, and all post-dispatch durations (`dispatch_wait_min`, `pickup_travel_min`, `last_mile_min`, `total_delivery_min`).

### Demand Hotspot Clustering (K-Means)
- **Features:** `['delivery_lat', 'delivery_lon', 'hour_of_day']`

### Scenario C: Operational Anomaly Detection (Isolation Forest, Post-Delivery)
- **Features (11):** `['distance_km', 'driver_to_restaurant_km', 'item_count', 'subtotal_paise', 'prep_duration_min', 'dispatch_wait_min', 'pickup_travel_min', 'last_mile_min', 'total_delivery_min', 'rejection_count', 'effective_speed_kmh']`
- *Note:* `is_synthetic_anomaly` and `anomaly_type` are strictly excluded from all feature matrices and used solely for offline evaluation.
