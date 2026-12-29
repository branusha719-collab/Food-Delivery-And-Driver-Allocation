import PageHead from "../components/PageHead.jsx";
import { useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { request } from "../api/client.js";

const label = (s) => s.replace(/_/g, " ");

export default function Experiments() {
  const [data, setData] = useState(null);
  const [metric, setMetric] = useState("avg_delivery_time_min");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  async function run() {
    setBusy(true); setError(null);
    try { setData(await request("/api/simulation/compare", { method: "POST", body: {} })); }
    catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }

  const summary = data?.summaryByStrategy ?? {};
  const metrics = Object.keys(Object.values(summary)[0] ?? {});
  const rows = Object.entries(summary).map(([name, m]) => ({ name: label(name), mean: m[metric]?.mean }));

  return (
    <>
      <PageHead title="Dispatch experiment" text="Compare driver dispatch strategies on simulated orders.">
      <button className="btn btn-primary" onClick={run} disabled={busy}>{busy ? "Running…" : "Compare strategies"}</button>
      </PageHead>
      {error && <div className="alert" role="alert">{error}</div>}
      {data && (
        <section>
          <label>Metric <select value={metric} onChange={(e) => setMetric(e.target.value)}>
            {metrics.map((m) => <option key={m} value={m}>{label(m)}</option>)}
          </select></label>
          <ResponsiveContainer width="100%" height={300}>
            <BarChart data={rows}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="name" />
              <YAxis />
              <Tooltip />
              <Bar dataKey="mean" fill="#1d4ed8" />
            </BarChart>
          </ResponsiveContainer>
          <p className="muted">{data.syntheticSimulationNotice}</p>
        </section>
      )}
    </>
  );
}
