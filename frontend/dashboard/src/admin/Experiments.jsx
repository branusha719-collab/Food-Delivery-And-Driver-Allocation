import PageHead, { readable } from "../components/PageHead.jsx";
import { useState } from "react";
import { RankList } from "../components/Charts.jsx";
import { request } from "../api/client.js";
import { bestValue } from "../lib/insights.js";

const NAMES = {
  fifo: "First come, first served", nearest: "Nearest driver",
  workload_balanced: "Balanced workload", ml_dispatch: "ML-assisted",
};
const label = (s) => NAMES[s] ?? readable(s);
// Every figure the simulation returns, as [name, unit].
const METRICS = {
  avg_delivery_time_min: ["Average delivery time", "min"], median_delivery_time_min: ["Middle delivery time (half are faster)", "min"],
  p90_delivery_time_min: ["Slow delivery time (9 in 10 are faster)", "min"], avg_pickup_wait_min: ["Average wait at the restaurant", "min"],
  avg_dispatch_wait_min: ["Average wait for a driver", "min"], late_delivery_pct: ["Late orders", "%"], driver_utilization_pct: ["Drivers busy", "%"],
  workload_fairness_gini: ["Uneven working time (0 is even)", ""], delivery_count_gini: ["Uneven number of deliveries (0 is even)", ""],
  workload_std_busy_min: ["Spread of working time between drivers", "min"], workload_std_deliveries: ["Spread of deliveries between drivers", "deliveries"],
  total_travel_km: ["Total driver travel", "km"], deadhead_pickup_km: ["Travel without food, to the restaurant", "km"], unassigned_orders: ["Orders without a driver", "orders"],
};
const metricName = (m) => METRICS[m]?.[0] ?? readable(m);
const withUnit = (m, value) => {
  const unit = METRICS[m]?.[1] ?? "";
  return `${value.toLocaleString("en-IN", { maximumFractionDigits: 2 })}${unit === "%" ? "" : " "}${unit}`.trim();
};

const COLUMNS = [
  ["avg_delivery_time_min", "Average delivery", " min", "low"],
  ["late_delivery_pct", "Late orders", "%", "low"],
  ["total_travel_km", "Total driver travel", " km", "low"],
  ["driver_utilization_pct", "Drivers busy", "%", null],
];

const oneDecimal = (n) => (n == null ? "" : n.toLocaleString("en-IN", { minimumFractionDigits: 1, maximumFractionDigits: 1 }));

/** The figures people ask about, with the best value in each column marked. */
function Comparison({ summary }) {
  const rows = Object.entries(summary);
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
                  {oneDecimal(m[k]?.mean)}{unit}{" "}
                  {goal && oneDecimal(m[k]?.mean) === oneDecimal(bestValue(rows, k)) && <span className="pill pill-ok">Best</span>}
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
          <label className="metric">Compare<select value={metric} onChange={(e) => setMetric(e.target.value)}>
            {metrics.map((m) => <option key={m} value={m}>{metricName(m)}</option>)}
          </select></label>
          <RankList rows={rows.map((r) => ({ name: r.name, value: r.mean, text: withUnit(metric, r.mean) }))} />
          <p className="source">Averages of {data.nSeeds} simulated shifts in Bengaluru. These are not results from real deliveries.</p>
        </section>
      )}
    </>
  );
}
