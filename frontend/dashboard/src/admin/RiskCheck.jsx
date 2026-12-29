import PageHead, { Cards, readable } from "../components/PageHead.jsx";
import { MODEL_NOTICE } from "../lib/insights.js";
import { useState } from "react";
import { request } from "../api/client.js";

// Choices as { what the model expects: what people read }
const ZONES = {
  BLR_BLD: "Bellandur", BLR_HSR: "HSR Layout", BLR_IND: "Indiranagar", BLR_JAY: "Jayanagar",
  BLR_KOR: "Koramangala", BLR_MAL: "Malleswaram", BLR_CBD: "MG Road", BLR_WHT: "Whitefield",
};
const CUISINES = ["Beef", "Breakfast", "Chicken", "Dessert", "Pasta", "Pork", "Seafood", "Vegan"];
const CHOICES = {
  restaurantZone: ZONES,
  deliveryZone: ZONES,
  cuisinePrimary: Object.fromEntries(CUISINES.map((c) => [c, c])),
  weatherCondition: { CLEAR: "Clear", CLOUDY: "Cloudy", LIGHT_RAIN: "Light rain", HEAVY_RAIN: "Heavy rain" },
};
const LABELS = {
  distanceKm: "Distance (km)", uniqueItemCount: "Different items", subtotalPaise: "Order value (₹)",
  istHour: "Hour of the day (0 to 23)", dayOfWeek: "Day (0 is Monday)", rainIntensity: "Rain strength (0 to 1)",
  trafficMultiplier: "Traffic (1 is normal)", cuisinePrimary: "Cuisine",
};
const ANY = "any"; // decimals allowed; the other fields are whole numbers
const LIMITS = {
  distanceKm: [0.1, 50, ANY], itemCount: [1, 100], uniqueItemCount: [1, 50], subtotalPaise: [0, 100000, ANY],
  restaurantRating: [1, 5, ANY], restaurantActiveOrders: [0, 500], onlineDriversInZone: [0, 500], istHour: [0, 23],
  dayOfWeek: [0, 6], rainIntensity: [0, 1, ANY], trafficMultiplier: [0.5, 5, ANY],
};
const raining = (weather) => weather.endsWith("RAIN");
const START = {
  distanceKm: 5, itemCount: 3, uniqueItemCount: 2, subtotalPaise: 500, restaurantRating: 4.2,
  restaurantActiveOrders: 4, onlineDriversInZone: 3, istHour: 20, dayOfWeek: 4,
  weatherCondition: "CLEAR", rainIntensity: 0, trafficMultiplier: 1.4,
  cuisinePrimary: "Chicken", restaurantZone: "BLR_JAY", deliveryZone: "BLR_KOR",
};

export default function RiskCheck() {
  const [form, setForm] = useState(START);
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  // The model accepts a rain strength only in rainy weather, and then it can't be 0.
  const set = (key, value) => setForm((f) => ({
    ...f, [key]: value,
    ...(key === "weatherCondition" && { rainIntensity: !raining(value) ? 0 : Number(f.rainIntensity) || (value === "HEAVY_RAIN" ? 0.8 : 0.3) }),
  }));

  async function check(e) {
    e.preventDefault();
    setBusy(true); setError(null); setResult(null);
    const body = Object.fromEntries(Object.entries(form).map(([k, v]) => [k, CHOICES[k] ? v : Number(v)]));
    body.subtotalPaise = Math.round(body.subtotalPaise * 100); // the form asks for rupees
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
      <PageHead title="Late-risk check" text="Try out an imaginary order and see what the model expects." />
      <form className="filters" onSubmit={check}>
        {Object.keys(START).map((k) => (
          <label key={k}>{LABELS[k] ?? readable(k)}
            {CHOICES[k] ? (
              <select value={form[k]} onChange={(e) => set(k, e.target.value)}>
                {Object.entries(CHOICES[k]).map(([code, name]) => <option key={code} value={code}>{name}</option>)}
              </select>
            ) : (
              <input required type="number" step={LIMITS[k][2] ?? 1} min={k === "rainIntensity" && raining(form.weatherCondition) ? 0.01 : LIMITS[k][0]}
                max={k === "uniqueItemCount" ? Math.min(50, form.itemCount || 50) : LIMITS[k][1]} disabled={k === "rainIntensity" && !raining(form.weatherCondition)}
                value={form[k]} onChange={(e) => set(k, e.target.value)} />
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
            ["Risk score", `${Math.round(result.risk.lateRiskProbability * 100)} / 100`],
            ["Risk level", readable(result.risk.riskTier)],
          ]} />
          <p className="muted">The risk score only ranks orders: a higher score means more likely to be late. It is not a probability, so 40 does not mean 40 of 100 such orders are late. {MODEL_NOTICE}</p>
        </>
      )}
    </>
  );
}
