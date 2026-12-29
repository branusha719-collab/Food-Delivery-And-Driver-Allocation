"""How accurate the models are: their test results, and predictions against real deliveries."""
from app.utils import order_status as S

RECENT = 10


def _selected(models: list[dict], name: str) -> dict:
    return next(m for m in models if m["model"] == name)["test"]


def test_results(registry) -> dict:
    """The figures saved when the models were trained, on simulated orders they had not seen."""
    eta, risk = registry.eta_metadata(), registry.late_risk_metadata()["stages"]["placement_PLACED"]
    anomaly, hotspots = registry.anomaly_metadata(), registry.hotspots_metadata()
    late = _selected(risk["models"], risk["selected_model"])
    c = late["confusion_matrix"]
    orders = sum(c.values())
    return {
        "eta": {
            "maeMinutes": _selected(eta["models"], eta["selected_model"])["mae_min"],
            "baselineMaeMinutes": eta["heuristic_baseline_promised_eta"]["test"]["mae_min"],
            "insideRangePct": round(100 * eta["quantile_intervals"]["test_interval"]["coverage_80pct"], 1),
            "testOrders": eta["split_sizes"]["test"],
        },
        "lateRisk": {
            "precision": late["precision"], "recall": late["recall"], "auc": late["roc_auc"],
            "accuracyPct": round(100 * (c["tp"] + c["tn"]) / orders, 1),
            "alwaysOnTimeAccuracyPct": round(100 * (c["tn"] + c["fp"]) / orders, 1),
            "testOrders": orders,
        },
        "anomaly": {k: anomaly["test_metrics"][k] for k in ("precision", "recall")},
        "hotspots": {
            # Measured on later orders that were not used to place the clusters.
            "deliverySilhouette": hotspots["out_of_sample_stability"]["delivery_eval_silhouette"],
            "pickupSilhouette": hotspots["out_of_sample_stability"]["pickup_eval_silhouette"],
        },
    }


def _compare(orders: list[dict]) -> dict | None:
    """Average miss of the model and of the simple rule, on the same delivered orders."""
    if not orders:
        return None
    n = len(orders)
    return {
        "orders": n,
        "maeMinutes": round(sum(abs(o["prediction"]["errorMinutes"]) for o in orders) / n, 1),
        "baselineMaeMinutes": round(
            sum(abs(o["actualMinutes"] - o["promisedEtaMinutes"]) for o in orders) / n, 1),
        "insideRangePct": round(100 * sum(
            o["prediction"]["lowMinutes"] <= o["actualMinutes"] <= o["prediction"]["highMinutes"]
            for o in orders) / n, 1),
    }


def delivered_orders(db) -> dict:
    """Generated demo orders are counted apart, so they can't make the real figures look better."""
    fields = {"prediction": 1, "actualMinutes": 1, "promisedEtaMinutes": 1, "createdAt": 1, "demo": 1}
    orders = list(db.orders.find(
        {"status": S.DELIVERED, "prediction.errorMinutes": {"$exists": True}}, fields)
        .sort("createdAt", -1))
    real = [o for o in orders if not o.get("demo")]
    demo = [o for o in orders if o.get("demo")]
    return {
        "real": _compare(real),
        "demo": _compare(demo),
        "recent": [{
            "orderId": o["_id"], "placedAt": o["createdAt"], "demo": bool(o.get("demo")),
            "actualMinutes": o["actualMinutes"],
            **{k: o["prediction"][k] for k in ("etaMinutes", "lowMinutes", "highMinutes",
                                               "errorMinutes", "inputSources")},
        } for o in (real + demo)[:RECENT]],
    }
