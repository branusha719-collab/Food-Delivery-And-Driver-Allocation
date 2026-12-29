import PageHead, { readable } from "../components/PageHead.jsx";
import { useState } from "react";
import { request } from "../api/client.js";
import Accuracy from "./Accuracy.jsx";
import { useAsync } from "../lib/useAsync.js";

const START = {
  distanceKm: 5, driverToRestaurantKm: 2, itemCount: 3, subtotalPaise: 50000, prepDurationMin: 18,
  dispatchWaitMin: 4, pickupTravelMin: 8, lastMileMin: 15, totalDeliveryMin: 45, rejectionCount: 0, effectiveSpeedKmh: 20,
};

// Dates and yes/no values as people write them.
const show = (v) => {
  if (typeof v === "boolean") return v ? "Yes" : "No";
  if (typeof v === "string" && /^\d{4}-\d\d-\d\dT/.test(v)) {
    return new Date(v).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });
  }
  if (/^\w+$/.test(v) && typeof v === "string") return readable(v); // codes such as PLACED
  if (typeof v === "number") return String(Math.round(v * 1000) / 1000);
  if (v?.feature) return `${readable(v.feature)} (${show(v.zScore)})`;
  return Array.isArray(v) ? v.map(show).join(", ") : String(v ?? "None");
};
const isGroup = (v) => v && typeof v === "object" && !Array.isArray(v);

const Facts = ({ data }) => (
  <dl className="facts">
    {Object.entries(data).map(([k, v]) => (
      <div key={k}><dt>{readable(k)}</dt><dd>{isGroup(v) ? Object.values(v).map(show).join(", ") : show(v)}</dd></div>
    ))}
  </dl>
);

function Health({ data }) {
  const groups = Object.entries(data).filter(([, v]) => isGroup(v));
  const single = Object.fromEntries(Object.entries(data).filter(([, v]) => !isGroup(v)));
  const files = groups.find(([k]) => k === "artifacts")?.[1] ?? {};
  const models = groups.find(([k]) => k === "models")?.[1] ?? {};
  return (
    <>
      <div className="chips" aria-label="Model files">
        {Object.entries(files).map(([k, f]) => (
          <span key={k} className={`pill ${f.loaded ? "pill-ok" : "pill-bad"}`}>{readable(k)}: {f.loaded ? "loaded" : "missing"}</span>
        ))}
      </div>
      <div className="fact-grid">
        {Object.entries(models).map(([k, m]) => <div className="panel" key={k}><h2>{readable(k)}</h2><Facts data={m} /></div>)}
      </div>
      <section><h2>Service</h2><Facts data={single} /></section>
    </>
  );
}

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
      <PageHead title="Model status" text="How well the prediction models work, their health, and a manual anomaly check." />
      <Accuracy />
      {health.error && <div className="alert" role="alert">{health.error.message} <button className="btn" onClick={health.reload}>Try again</button></div>}
      {health.data && <Health data={health.data} />}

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
      {result && <section><h2>Result</h2><Facts data={result} /></section>}
    </>
  );
}
