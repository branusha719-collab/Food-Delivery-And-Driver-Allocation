import PageHead, { Cards, readable } from "../components/PageHead.jsx";
import { useState } from "react";
import { request } from "../api/client.js";
import { useAsync } from "../lib/useAsync.js";

const START = {
  distanceKm: 5, driverToRestaurantKm: 2, itemCount: 3, subtotalPaise: 50000, prepDurationMin: 18,
  dispatchWaitMin: 4, pickupTravelMin: 8, lastMileMin: 15, totalDeliveryMin: 45, rejectionCount: 0, effectiveSpeedKmh: 20,
};

const show = (v) => (v && typeof v === "object" ? JSON.stringify(v) : String(v));
const Fields = ({ data }) => (
  <ul>{Object.entries(data).map(([k, v]) => <li key={k}><strong>{readable(k)}:</strong> {show(v)}</li>)}</ul>
);

export default function ModelStatus() {
  const health = useAsync(() => request("/api/ml/health"), []);
  const [form, setForm] = useState(START);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);

  async function score(e) {
    e.preventDefault();
    setError(null); setResult(null);
    const body = Object.fromEntries(Object.entries(form).map(([k, v]) => [k, Number(v)]));
    try { setResult(await request("/api/ml/anomalies/score", { method: "POST", body })); }
    catch (err) { setError(err.message); }
  }

  return (
    <>
      <PageHead title="Model status" text="Health of the prediction models and a manual anomaly check." />
      {health.error && <div className="alert" role="alert">{health.error.message}</div>}
      {health.data && <Fields data={health.data} />}

      <h2>Anomaly check</h2>
      <p className="muted">Scores one completed delivery from the values below.</p>
      <form className="filters" onSubmit={score}>
        {Object.keys(START).map((k) => (
          <label key={k}>{readable(k)}
            <input required type="number" step="any" value={form[k]} onChange={(e) => setForm({ ...form, [k]: e.target.value })} />
          </label>
        ))}
        <button className="btn btn-primary">Check</button>
      </form>
      {error && <div className="alert" role="alert">{error}</div>}
      {result && <Fields data={result} />}
    </>
  );
}
