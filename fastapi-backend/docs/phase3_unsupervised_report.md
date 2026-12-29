# Phase 3 Unsupervised Machine Learning Report

> **Data Source:** `synthetic_bangalore_v1` (Synthetic Bangalore delivery dataset; train=12,872 completed deliveries). Metrics reflect synthetic evaluation.

---

## 1. Demand Hotspot Detection (K-Means Clustering)
- **Spatial Projection:** `bengaluru_local_tangent_plane_km` (`dy_km = (lat - 12.95) * 111.0; dx_km = (lon - 77.64) * 111.32 * cos(radians(12.95))`), ensuring isotropic Euclidean kilometer distances (eliminating raw lat/lon degree anisotropy).
- **P90 Density Metric Definition:** `density_orders_per_km2 = (0.90 * order_count) / (pi * max(p90_radius_km, 0.3)^2)` — divides the 90% enclosed orders (`0.90 * order_count`) by the P90 circle area `pi * p90_radius_km^2`.
- **Hotspot Types Distinguished:**
  - **Delivery Hotspots:** Geographic **customer delivery-demand zones** across Bengaluru.
  - **Pickup Hotspots:** **Order-weighted restaurant supply/pickup hubs** (24 fixed restaurant locations weighted by order volume).
- **Selected K (Delivery Hotspots):** `K = 5` (Silhouette `0.4795`, Davies-Bouldin `0.6812`, selected via Elbow + Silhouette across K=3..12)
- **Selected K (Pickup Hotspots):** `K = 8` (Silhouette `0.7835`, Davies-Bouldin `0.3800`, selected via Elbow + Silhouette across K=3..12)
- **Out-of-sample stability (Val split, n=2,758):** Delivery Silhouette `0.4731`, Pickup Silhouette `0.7819`

### K-Value Sweep (Delivery-Demand Hotspots — Tangent-Plane km)
| K | Inertia (km²) | Silhouette Score | Davies-Bouldin | Combined Score |
|---:|---:|---:|---:|---:|
| 3 | 178,115.74 | 0.4527 | 0.7612 | 0.2943 |
| 4 | 126,196.47 | 0.4282 | 0.7629 | 0.3388 |
| 5 **(Selected)** | 81,763.28 | 0.4795 | 0.6812 | 0.4195 |
| 6 | 67,268.37 | 0.4596 | 0.7129 | 0.4012 |
| 7 | 55,190.91 | 0.4546 | 0.7440 | 0.3883 |
| 8 | 47,154.04 | 0.4633 | 0.7143 | 0.3771 |
| 9 | 44,613.30 | 0.4434 | 0.7778 | 0.3377 |
| 10 | 42,247.35 | 0.3945 | 0.9237 | 0.2792 |
| 12 | 37,606.40 | 0.3531 | 1.0104 | 0.2295 |

### K-Value Sweep (Pickup Supply Hubs — Tangent-Plane km)
| K | Inertia (km²) | Silhouette Score | Davies-Bouldin | Combined Score |
|---:|---:|---:|---:|---:|
| 3 | 137,071.28 | 0.5357 | 0.6623 | 0.3482 |
| 4 | 84,526.51 | 0.5682 | 0.5842 | 0.4362 |
| 5 | 39,152.92 | 0.6737 | 0.4732 | 0.5582 |
| 6 | 23,719.14 | 0.7072 | 0.4537 | 0.5778 |
| 7 | 15,778.46 | 0.7321 | 0.4111 | 0.5778 |
| 8 **(Selected)** | 8,047.25 | 0.7835 | 0.3800 | 0.5947 |
| 9 | 6,732.19 | 0.7706 | 0.3929 | 0.5578 |
| 10 | 5,718.14 | 0.7667 | 0.3628 | 0.5262 |
| 12 | 4,058.65 | 0.7907 | 0.3236 | 0.5140 |

### Delivery-Demand Hotspots Summary (Customer Delivery-Demand Zones)
| Cluster | Nearest Zone | Centroid (Lat, Lon) | Orders | P90 Orders (`0.9*N`) | Share | P90 Radius (km) | P90 Density (orders/km²) | Avg Value (₹) | Peak Hours (IST) | Weekend Share |
|---|---|---|---:|---:|---:|---:|---:|---:|---|---:|
| `D1` | Bellandur | (12.9208, 77.6614) | 3,279 | 2,951.1 | 25.47% | 3.75 | 66.87 | 57.50 | [20, 21, 19] | 27.11% |
| `D3` | Indiranagar | (12.9766, 77.6294) | 3,151 | 2,835.9 | 24.48% | 3.49 | 74.29 | 59.52 | [20, 13, 19] | 28.31% |
| `D4` | Jayanagar | (12.9278, 77.6066) | 3,041 | 2,736.9 | 23.62% | 3.55 | 69.00 | 57.26 | [20, 19, 21] | 27.75% |
| `D0` | Malleswaram | (12.9995, 77.5742) | 1,797 | 1,617.3 | 13.96% | 3.85 | 34.70 | 57.89 | [20, 19, 12] | 28.71% |
| `D2` | Whitefield | (12.9696, 77.7489) | 1,604 | 1,443.6 | 12.46% | 3.84 | 31.22 | 54.77 | [20, 21, 19] | 29.49% |

### Pickup Hotspots Summary (Order-Weighted Restaurant Supply/Pickup Hubs)
| Cluster | Nearest Zone | Centroid (Lat, Lon) | Orders | Share | P90 Radius (km) | Peak Hours (IST) |
|---|---|---|---:|---:|---:|---|
| `P5` | Indiranagar | (12.9779, 77.6396) | 1,721 | 13.37% | 0.68 | [20, 19, 21] |
| `P2` | MG Road / CBD | (12.9776, 77.6115) | 1,698 | 13.19% | 0.93 | [19, 20, 21] |
| `P1` | Whitefield | (12.9663, 77.7513) | 1,670 | 12.97% | 1.29 | [20, 21, 13] |
| `P3` | Bellandur | (12.9293, 77.6740) | 1,606 | 12.48% | 0.92 | [20, 19, 12] |
| `P7` | HSR Layout | (12.9104, 77.6493) | 1,600 | 12.43% | 1.22 | [20, 21, 19] |
| `P0` | Koramangala | (12.9299, 77.6286) | 1,580 | 12.27% | 0.84 | [20, 13, 19] |
| `P6` | Jayanagar | (12.9270, 77.5896) | 1,541 | 11.97% | 0.85 | [20, 21, 12] |
| `P4` | Malleswaram | (13.0000, 77.5686) | 1,456 | 11.31% | 0.97 | [19, 20, 12] |

- **Peak Hour Breakdown (IST, all train orders):** `{'0': 119, '1': 74, '2': 41, '3': 32, '4': 21, '5': 52, '6': 83, '7': 239, '8': 456, '9': 549, '10': 456, '11': 534, '12': 1061, '13': 1145, '14': 774, '15': 439, '16': 552, '17': 585, '18': 707, '19': 1234, '20': 1410, '21': 1207, '22': 766, '23': 336}`
- **Weekday Breakdown (0=Mon..6=Sun):** `{'0': 1776, '1': 1880, '2': 1882, '3': 1864, '4': 1856, '5': 1743, '6': 1871}`

---

## 2. Operational Anomaly Detection (Isolation Forest — Retrospective)
- **Scope & Limitations:** Retrospective post-delivery anomaly detection using completed order stage durations and summary operational metrics. Evaluation labels (is_synthetic_anomaly, anomaly_type) were strictly excluded from model inputs. This model does NOT detect real-time GPS spoofing/fraud or prevent anomalies prior to completion.
- **Model Input Features (11):** `['distance_km', 'driver_to_restaurant_km', 'item_count', 'subtotal_paise', 'prep_duration_min', 'dispatch_wait_min', 'pickup_travel_min', 'last_mile_min', 'total_delivery_min', 'rejection_count', 'effective_speed_kmh']`
- **Excluded Evaluation-Only Labels:** `['is_synthetic_anomaly', 'anomaly_type']`
- **Selected Contamination (via Val F1):** `0.035`

### Contamination Sweep (Validation Split)
| Contamination | Val Precision | Val Recall | Val F1 | Val ROC-AUC (Score) | Val PR-AUC (Score) |
|---:|---:|---:|---:|---:|---:|
| 0.02 | 0.6081 | 0.4167 | 0.4945 | 0.9476 | 0.4908 |
| 0.03 | 0.5258 | 0.4722 | 0.4976 | 0.9476 | 0.4908 |
| 0.035 **(Selected)** | 0.5047 | 0.5000 | 0.5023 | 0.9476 | 0.4908 |
| 0.05 | 0.4106 | 0.5741 | 0.4788 | 0.9476 | 0.4908 |
| 0.07 | 0.3363 | 0.6944 | 0.4532 | 0.9476 | 0.4908 |

### Held-Out Test Evaluation (Evaluated Against Synthetic Anomaly Labels)
- **Precision:** `0.4078` | **Recall:** `0.4516` | **F1:** `0.4286`
- **Score Ranking ROC-AUC:** `0.9463` | **Score Ranking PR-AUC:** `0.3911`
- **Flagged Rate:** `3.73%` (true synthetic rate `3.37%`)
- **Confusion Matrix:** `TN=2605, FP=61, FN=51, TP=42`

### Detection Recall by Synthetic Anomaly Type (Test)
| Anomaly Type | Total | Detected | Recall |
|---|---:|---:|---:|
| `KITCHEN_STALL` | 35 | 11 | 31.43% |
| `ORDER_OUTLIER` | 15 | 15 | 100.00% |
| `REJECTION_CASCADE` | 13 | 10 | 76.92% |
| `ROUTE_DETOUR` | 30 | 6 | 20.00% |

### False Positive & False Negative Error Analysis (Test)
- **False Positives (`FP=61`):** `{"count": 61, "mean_distance_km": 13.29, "mean_prep_min": 18.57, "mean_dispatch_wait_min": 3.48, "mean_last_mile_min": 64.77, "mean_total_delivery_min": 98.62, "mean_rejection_count": 0.48, "mean_subtotal_paise": 7701.64, "mean_speed_kmh": 12.87}`
- **False Negatives (`FN=51`):** `{"count": 51, "mean_distance_km": 2.57, "mean_prep_min": 34.55, "mean_dispatch_wait_min": 3.03, "mean_last_mile_min": 27.95, "mean_total_delivery_min": 75.14, "mean_rejection_count": 0.49, "mean_subtotal_paise": 4805.75, "mean_speed_kmh": 7.37, "missed_by_type": {"ROUTE_DETOUR": 24, "KITCHEN_STALL": 24, "REJECTION_CASCADE": 3}}`

---

## 3. Generated Figures & Saved Artifacts
- **Figures:** `{'hotspots': {'k_selection': '/Users/anushabr/Documents/Food-Delivery-And-Driver-Allocation/fastapi-backend/docs/figures/phase3/hotspots_k_selection.png', 'clusters_map': '/Users/anushabr/Documents/Food-Delivery-And-Driver-Allocation/fastapi-backend/docs/figures/phase3/hotspots_bengaluru_clusters.png', 'demand_heatmap': '/Users/anushabr/Documents/Food-Delivery-And-Driver-Allocation/fastapi-backend/docs/figures/phase3/hotspots_demand_heatmap.png'}, 'anomaly': {'score_distribution': '/Users/anushabr/Documents/Food-Delivery-And-Driver-Allocation/fastapi-backend/docs/figures/phase3/anomaly_score_distribution.png', 'feature_space': '/Users/anushabr/Documents/Food-Delivery-And-Driver-Allocation/fastapi-backend/docs/figures/phase3/anomaly_feature_space.png'}}`
- **Artifacts (`fastapi-backend/artifacts/`):**
  - `hotspots/delivery_hotspot_pipeline.joblib`, `hotspots/pickup_hotspot_pipeline.joblib`, `hotspots/hotspots_metadata.json`
  - `anomaly/isolation_forest_pipeline.joblib`, `anomaly/anomaly_metadata.json`
  - `phase3_metrics.json`
