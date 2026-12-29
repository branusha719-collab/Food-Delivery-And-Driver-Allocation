import PageHead, { Cards, readable } from "../components/PageHead.jsx";
import { useState } from "react";
import { request } from "../api/client.js";

const ZONES = ["BLR_BLD", "BLR_CBD", "BLR_HSR", "BLR_IND", "BLR_JAY", "BLR_KOR", "BLR_MAL", "BLR_WHT"];
const CHOICES = {
  restaurantZone: ZONES,
  deliveryZone: ZONES,
  cuisinePrimary: ["Beef", "Breakfast", "Chicken", "Dessert", "Pasta", "Pork", "Seafood", "Vegan"],
  weatherCondition: ["CLEAR", "CLOUDY", "LIGHT_RAIN", "HEAVY_RAIN"],
};
const START = {
  distanceKm: 5, itemCount: 3, uniqueItemCount: 2, subtotalPaise: 50000, restaurantRating: 4.2,
  restaurantActiveOrders: 4, onlineDriversInZone: 3, istHour: 20, dayOfWeek: 4,
  weatherCondition: "CLEAR", rainIntensity: 0, trafficMultiplier: 1.4,
  cuisinePrimary: "Chicken", restaurantZone: "BLR_JAY", deliveryZone: "BLR_KOR",
};

export default function RiskCheck() {
  const [form, setForm] = useState(START);
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  async function check(e) {
    e.preventDefault();
    setBusy(true); setError(null); setResult(null);
    const body = Object.fromEntries(Object.entries(form).map(([k, v]) => [k, CHOICES[k] ? v : Number(v)]));
    try {
      const [eta, risk] = await Promise.all([
        request("/api/ml/predict/eta", { method: "POST", body }),
        request("/api/ml/predict/late-risk", { method: "POST", body }),
      ]);
      setResult({ eta, risk });
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }

  return (
    <>
      <PageHead title="Late-risk check" text="What-if prediction from the values below, not a live order. Day 0 is Monday. Rain intensity must be 0 unless it is raining." />
      <form className="filters" onSubmit={check}>
        {Object.keys(START).map((k) => (
          <label key={k}>{readable(k)}
            {CHOICES[k] ? (
              <select value={form[k]} onChange={(e) => setForm({ ...form, [k]: e.target.value })}>
                {CHOICES[k].map((c) => <option key={c}>{c}</option>)}
              </select>
            ) : (
              <input required type="number" step="any" value={form[k]} onChange={(e) => setForm({ ...form, [k]: e.target.value })} />
            )}
          </label>
        ))}
        <button className="btn btn-primary" disabled={busy}>{busy ? "Checking…" : "Predict"}</button>
      </form>
      {error && <div className="alert" role="alert">{error}</div>}
      {result && (
        <>
          <Cards items={[
            ["Estimated time", `${result.eta.etaMinutes} min`],
            ["Late risk", `${Math.round(result.risk.lateRiskProbability * 100)}%`],
            ["Risk level", result.risk.riskTier],
          ]} />
          <p className="muted">{result.risk.syntheticModelNotice}</p>
        </>
      )}
    </>
  );
}
