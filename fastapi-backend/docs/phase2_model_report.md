# Phase 2 Model Training & Evaluation Report

> **Data Source:** `synthetic_bangalore_v1` (Synthetic Bangalore delivery dataset). All metrics below reflect **synthetic evaluation** on chronological splits (train=12,872, val=2,758, test=2,759) and must not be interpreted as live production metrics.

---

## 1. Delivery ETA Prediction (Regression — Order Placement `PLACED`)
- **Selected model (by validation MAE):** `HistGradientBoostingRegressor`
- **Features (19):** `['distance_km', 'item_count', 'unique_item_count', 'subtotal_paise', 'restaurant_rating', 'restaurant_active_orders', 'online_drivers_in_zone', 'hour_sin', 'hour_cos', 'dow_sin', 'dow_cos', 'is_weekend', 'is_peak_hour', 'rain_intensity', 'traffic_multiplier', 'cuisine_primary', 'restaurant_zone', 'delivery_zone', 'weather_condition']`
- **Leakage check:** Strictly uses placement-time features; excludes driver attributes, `prep_duration_min`, `rejection_count`, and `promised_eta_min`.

### ETA Model Comparison (Validation & Held-Out Test)
| Model | Val MAE (min) | Val RMSE | Val R² | Val <=5m Acc | Test MAE (min) | Test RMSE | Test R² | Test <=5m Acc |
|---|---|---|---|---|---|---|---|---|
| *Promised ETA Heuristic (Baseline)* | 5.486 | 9.287 | 0.6775 | 63.96% | 5.618 | 9.555 | 0.6758 | 64.04% |
| `DummyRegressor(median)` | 11.667 | 16.934 | -0.0722 | 31.54% | 11.862 | 17.354 | -0.0694 | 31.46% |
| `Ridge` | 5.275 | 8.257 | 0.7451 | 63.09% | 5.314 | 8.450 | 0.7465 | 62.74% |
| `RandomForestRegressor` | 5.306 | 8.226 | 0.7470 | 61.68% | 5.423 | 8.464 | 0.7456 | 60.75% |
| `HistGradientBoostingRegressor` **(Selected)** | 5.196 | 8.109 | 0.7542 | 63.09% | 5.200 | 8.276 | 0.7568 | 61.94% |

### P10 / P50 / P90 Quantile Prediction Intervals (HistGradientBoosting `loss='quantile'`)
- **Validation [P10, P90] coverage:** 77.27% (mean width `13.26 min`), P50 MAE `5.057 min`
- **Test [P10, P90] coverage:** 75.35% (mean width `13.26 min`), P50 MAE `5.111 min`

### Top 10 ETA Features (Validation Permutation Importance)
| Rank | Feature | Mean Importance (MAE increase) | Std |
|---|---|---|---|
| 1 | `distance_km` | 9.3936 | 0.1698 |
| 2 | `traffic_multiplier` | 1.9768 | 0.0190 |
| 3 | `cuisine_primary` | 0.5699 | 0.0113 |
| 4 | `item_count` | 0.3977 | 0.0300 |
| 5 | `restaurant_active_orders` | 0.0783 | 0.0104 |
| 6 | `subtotal_paise` | 0.0294 | 0.0103 |
| 7 | `delivery_zone` | 0.0241 | 0.0103 |
| 8 | `unique_item_count` | 0.0016 | 0.0032 |
| 9 | `is_peak_hour` | 0.0010 | 0.0023 |
| 10 | `hour_sin` | 0.0002 | 0.0028 |

### Test Error Analysis Slices (Selected ETA Model)
- **By Weather:** `{"CLEAR": {"count": 1534, "mae_min": 5.252, "bias_min": 0.315, "within_5min_acc": 0.6167}, "CLOUDY": {"count": 651, "mae_min": 4.874, "bias_min": -0.227, "within_5min_acc": 0.6406}, "HEAVY_RAIN": {"count": 130, "mae_min": 5.994, "bias_min": 1.716, "within_5min_acc": 0.5769}, "LIGHT_RAIN": {"count": 444, "mae_min": 5.266, "bias_min": -0.306, "within_5min_acc": 0.6104}}`
- **By Distance Bucket:** `{"0-2km": {"count": 921, "mae_min": 4.552, "bias_min": -0.143, "within_5min_acc": 0.671}, "2-5km": {"count": 1219, "mae_min": 5.165, "bias_min": 0.406, "within_5min_acc": 0.6292}, "5-10km": {"count": 426, "mae_min": 5.474, "bias_min": -0.326, "within_5min_acc": 0.5587}, "10km+": {"count": 193, "mae_min": 7.91, "bias_min": 1.023, "within_5min_acc": 0.4456}}`
- **By Peak Hour:** `{"0": {"count": 1081, "mae_min": 5.173, "bias_min": 0.369, "within_5min_acc": 0.6346}, "1": {"count": 1678, "mae_min": 5.218, "bias_min": 0.014, "within_5min_acc": 0.6097}}`

---

## 2. Candidate-Driver Label Verification (Requirement 3)
- **Total training rows:** 12,872
- **Unique `order_id`s:** 12,872
- **Candidate-level counterfactual labels present?:** `False`
- **Limitation:** Candidate-level counterfactual driver labels are NOT available (1 row per completed order representing only the assigned driver's outcome). Accordingly: (1) the Placement (`PLACED`) classifier predicts late risk from order/restaurant/environmental features without driver assumptions; and (2) the `READY` (post-preparation, assigned-driver) classifier predicts late risk conditioned on the observed assigned driver and must NOT be treated as an unbiased counterfactual outcome predictor for arbitrary unchosen candidates.

---

## 3. Late-Delivery Risk Classification (`is_late`: `total_delivery_min > promised_eta_min + 5`)

### Stage A: Order-Placement Risk (`PLACED`, Zero Driver Assumptions)
- **Selected model (by validation PR-AUC + ROC-AUC):** `LogisticRegression` (val-tuned threshold = `0.45`)

| Model | Val Thr | Val ROC-AUC | Val PR-AUC | Val F1 | Val Brier | Test ROC-AUC | Test PR-AUC | Test Prec | Test Rec | Test F1 | Test Brier |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `DummyClassifier(most_frequent)` | 0.50 | 0.5000 | 0.2458 | 0.0000 | 0.2458 | 0.5000 | 0.2360 | 0.0000 | 0.0000 | 0.0000 | 0.2360 |
| `LogisticRegression` **(Selected)** | 0.45 | 0.6330 | 0.4378 | 0.4224 | 0.2310 | 0.6386 | 0.4436 | 0.2888 | 0.6774 | 0.4050 | 0.2291 |
| `RandomForestClassifier` | 0.42 | 0.6052 | 0.4321 | 0.4007 | 0.2099 | 0.6297 | 0.4519 | 0.2883 | 0.6651 | 0.4022 | 0.2055 |
| `HistGradientBoostingClassifier` | 0.16 | 0.6089 | 0.4337 | 0.4014 | 0.1678 | 0.6194 | 0.4493 | 0.2457 | 0.9063 | 0.3866 | 0.1585 |
| `HistGradientBoostingClassifier(Calibrated)` | 0.19 | 0.5956 | 0.4288 | 0.3970 | 0.1681 | 0.6147 | 0.4456 | 0.2627 | 0.7711 | 0.3919 | 0.1592 |

- **Test Confusion Matrix (`LogisticRegression` @ thr=0.45):** `TN=1022, FP=1086, FN=210, TP=441`

| Rank | Feature | Mean Importance (Val ROC-AUC drop) | Std |
|---|---|---|---|
| 1 | `distance_km` | 0.06872 | 0.00728 |
| 2 | `item_count` | 0.04318 | 0.00433 |
| 3 | `traffic_multiplier` | 0.02356 | 0.00122 |
| 4 | `delivery_zone` | 0.01257 | 0.00520 |
| 5 | `unique_item_count` | 0.01061 | 0.00158 |
| 6 | `restaurant_zone` | 0.00749 | 0.00323 |
| 7 | `cuisine_primary` | 0.00469 | 0.00397 |
| 8 | `restaurant_active_orders` | 0.00271 | 0.00121 |
| 9 | `subtotal_paise` | 0.00139 | 0.00034 |
| 10 | `weather_condition` | 0.00064 | 0.00063 |

### Stage B: Post-Prep Assigned-Delivery Risk (`READY`, Conditioned on Assigned Driver)
- **Selected model (by validation PR-AUC + ROC-AUC):** `HistGradientBoostingClassifier(Calibrated)` (val-tuned threshold = `0.38`)

| Model | Val Thr | Val ROC-AUC | Val PR-AUC | Val F1 | Val Brier | Test ROC-AUC | Test PR-AUC | Test Prec | Test Rec | Test F1 | Test Brier |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `DummyClassifier(most_frequent)` | 0.50 | 0.5000 | 0.2458 | 0.0000 | 0.2458 | 0.5000 | 0.2360 | 0.0000 | 0.0000 | 0.0000 | 0.2360 |
| `LogisticRegression` | 0.65 | 0.8881 | 0.7630 | 0.6907 | 0.1375 | 0.8909 | 0.7399 | 0.6380 | 0.7066 | 0.6706 | 0.1392 |
| `RandomForestClassifier` | 0.49 | 0.8849 | 0.7636 | 0.6976 | 0.1192 | 0.8874 | 0.7472 | 0.6554 | 0.6866 | 0.6707 | 0.1181 |
| `HistGradientBoostingClassifier` | 0.40 | 0.8982 | 0.7914 | 0.7118 | 0.1009 | 0.9021 | 0.7835 | 0.7000 | 0.6774 | 0.6885 | 0.0987 |
| `HistGradientBoostingClassifier(Calibrated)` **(Selected)** | 0.38 | 0.8990 | 0.7983 | 0.7103 | 0.0997 | 0.9039 | 0.7876 | 0.6779 | 0.7112 | 0.6942 | 0.0978 |

- **Test Confusion Matrix (`HistGradientBoostingClassifier(Calibrated)` @ thr=0.38):** `TN=1888, FP=220, FN=188, TP=463`

| Rank | Feature | Mean Importance (Val ROC-AUC drop) | Std |
|---|---|---|---|
| 1 | `driver_to_restaurant_km` | 0.19221 | 0.01000 |
| 2 | `prep_duration_min` | 0.14431 | 0.00519 |
| 3 | `distance_km` | 0.07802 | 0.00292 |
| 4 | `vehicle_type` | 0.05208 | 0.00577 |
| 5 | `cuisine_primary` | 0.01118 | 0.00084 |
| 6 | `traffic_multiplier` | 0.00932 | 0.00182 |
| 7 | `item_count` | 0.00588 | 0.00086 |
| 8 | `subtotal_paise` | 0.00466 | 0.00092 |
| 9 | `delivery_zone` | 0.00402 | 0.00089 |
| 10 | `restaurant_active_orders` | 0.00332 | 0.00126 |

---

## 4. Diagnostic Figures & Saved Artifacts
- **Plots:** `{'eta': {'actual_vs_predicted': '/Users/anushabr/Documents/Food-Delivery-And-Driver-Allocation/fastapi-backend/docs/figures/phase2/eta_actual_vs_predicted.png', 'residuals': '/Users/anushabr/Documents/Food-Delivery-And-Driver-Allocation/fastapi-backend/docs/figures/phase2/eta_residuals.png', 'feature_importance': '/Users/anushabr/Documents/Food-Delivery-And-Driver-Allocation/fastapi-backend/docs/figures/phase2/eta_feature_importance.png'}, 'late_risk': {'confusion_matrices': '/Users/anushabr/Documents/Food-Delivery-And-Driver-Allocation/fastapi-backend/docs/figures/phase2/late_risk_confusion_matrices.png', 'roc_pr_curves': '/Users/anushabr/Documents/Food-Delivery-And-Driver-Allocation/fastapi-backend/docs/figures/phase2/late_risk_roc_pr_curves.png', 'feature_importance': '/Users/anushabr/Documents/Food-Delivery-And-Driver-Allocation/fastapi-backend/docs/figures/phase2/late_risk_feature_importance.png'}}`
- **Saved model pipelines (`fastapi-backend/artifacts/`):**
  - `eta/eta_best_pipeline.joblib`, `eta/eta_p10_pipeline.joblib`, `eta/eta_p50_pipeline.joblib`, `eta/eta_p90_pipeline.joblib`, `eta/eta_metadata.json`
  - `late_risk/late_risk_placement_pipeline.joblib`, `late_risk/late_risk_ready_pipeline.joblib`, `late_risk/late_risk_metadata.json`
  - `phase2_metrics.json`
