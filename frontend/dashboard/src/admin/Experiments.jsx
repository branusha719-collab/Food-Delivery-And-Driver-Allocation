import PageHead from "../components/PageHead.jsx";
import { useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { request } from "../api/client.js";

const NAMES = {
  fifo: "First come, first served", nearest: "Nearest driver",
  workload_balanced: "Balanced workload", ml_dispatch: "ML-assisted",
};
const label = (s) => NAMES[s] ?? s.replace(/_/g, " ");

const COLUMNS = [
  ["avg_delivery_time_min", "Average delivery", " min", "low"],
  ["late_delivery_pct", "Late orders", "%", "low"],
  ["driver_utilization_pct", "Drivers busy", "%", null],
];

/** The three figures people ask about, with the best value in each column marked. */
function Comparison({ summary }) {
  const rows = Object.entries(summary);
  const best = (key) => Math.min(...rows.map(([, m]) => m[key]?.mean ?? Infinity));
  return (
    <div className="table-wrap scroll">
      <table>
        <thead><tr><th>Strategy</th>{COLUMNS.map(([k, name]) => <th key={k}>{name}</th>)}</tr></thead>
        <tbody>
          {rows.map(([name, m]) => (
            <tr key={name}>
              <td><strong>{label(name)}</strong></td>
              {COLUMNS.map(([k, , unit, goal]) => (
                <td key={k}>
                  {m[k]?.mean?.toFixed(1)}{unit}{" "}
                  {goal && m[k]?.mean === best(k) && <span className="pill pill-ok">Best</span>}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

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
      {busy && <div className="working" role="status" aria-label="Running the simulation" />}
      {!data && !busy && !error && (
        <section className="start">
          <h2>Which way of choosing drivers works best?</h2>
          <p>This replays the same simulated orders with each strategy: first come first served, nearest driver, balanced workload and ML-assisted. Every strategy gets identical orders, traffic and weather.</p>
        </section>
      )}
      {data && <Comparison summary={summary} />}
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
              <Bar dataKey="mean" fill="var(--brand)" maxBarSize={90} radius={[8, 8, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
          <p className="muted">{data.syntheticSimulationNotice}</p>
        </section>
      )}
    </>
  );
}
