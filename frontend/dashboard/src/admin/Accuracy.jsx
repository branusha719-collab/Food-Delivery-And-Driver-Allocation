import { request } from "../api/client.js";
import { useAsync } from "../lib/useAsync.js";
import { dateTime } from "../lib/format.js";
import { difference, percent } from "../lib/insights.js";

const min = (m) => `${m.toFixed(1)} min`;

/** [model, test result, what to compare it with]. It says so where a model doesn't beat the simple way. */
const testRows = ({ eta, lateRisk: late, anomaly, hotspots }) => [
  ["Arrival time", `Off by ${min(eta.maeMinutes)} on average. The actual time was inside the range ${eta.insideRangePct}% of the time.`,
    `A simple rule is off by ${min(eta.baselineMaeMinutes)}. The model gains ${(eta.baselineMaeMinutes - eta.maeMinutes).toFixed(1)} minutes on it.`],
  ["Late risk", `Finds ${percent(late.recall)} of late orders (recall). ${percent(late.precision)} of its warnings are right (precision). AUC ${late.auc.toFixed(2)}, where 0.5 is guessing.`,
    `Right about ${late.accuracyPct}% of orders. Always saying "on time" is right about ${late.alwaysOnTimeAccuracyPct}%, but finds no late order. A weak signal.`],
  ["Unusual deliveries", `Finds ${percent(anomaly.recall)} of the unusual deliveries (recall). ${percent(anomaly.precision)} of its warnings are right (precision).`,
    "Only a hint about what to look at, after the delivery."],
  ["Busy areas", `Silhouette ${hotspots.deliverySilhouette.toFixed(2)} for deliveries and ${hotspots.pickupSilhouette.toFixed(2)} for restaurants.`,
    "1 is perfectly separate groups, 0 is overlapping ones."],
];

const Block = ({ title, result, note }) => (
  <div>
    <h3>{title}</h3>
    <p>{result}</p>
    <p className="muted">{note}</p>
  </div>
);

const Compared = ({ title, data, empty }) => (data
  ? <Block title={title} result={`Off by ${min(data.maeMinutes)} on average, over ${data.orders} ${data.orders === 1 ? "delivery" : "deliveries"}. ${data.insideRangePct}% arrived inside the range.`}
      note={`The simple rule is off by ${min(data.baselineMaeMinutes)} on the same orders.`} />
  : <Block title={title} result="None yet." note={empty} />);

export default function Accuracy() {
  const { data, error, reload } = useAsync(() => request("/api/ml/accuracy"), []);
  if (error) return <div className="alert" role="alert">Couldn't load the accuracy figures. {error.message} <button className="btn" onClick={reload}>Try again</button></div>;
  if (!data) return null;
  const { real, demo, recent } = data.deliveredOrders;

  return (
    <>
      <section aria-labelledby="accuracy">
        <h2 id="accuracy">How accurate are the models?</h2>
        <p className="muted">The models were trained on simulated orders, not real ones. These results are from {data.testResults.eta.testOrders.toLocaleString("en-IN")} simulated orders they had not seen in training.</p>
        <div className="fact-grid">
          {testRows(data.testResults).map(([title, result, note]) => <Block key={title} title={title} result={result} note={note} />)}
        </div>
      </section>

      <section aria-labelledby="actual">
        <h2 id="actual">Predicted and actual delivery times</h2>
        <div className="fact-grid">
          <Compared title="Orders placed in the app" data={real} empty="Appears after the first delivery with a predicted time." />
          <Compared title="Generated demo orders" data={demo} empty="No demo data loaded." />
        </div>
        <p className="hint">Demo orders follow the same rules as the training data, so their figures say nothing about real deliveries.</p>
        <p className="hint">Distance is always estimated from the centre of the area, and traffic from the time of day. The table says where the weather came from.</p>
        {recent.length > 0 && (
          <div className="scroll">
            <table>
              <thead><tr><th>Order</th><th>Placed</th><th>Predicted</th><th>Actual</th><th>Difference</th><th>Weather</th></tr></thead>
              <tbody>
                {recent.map((o) => (
                  <tr key={o.orderId}>
                    <td>{o.orderId.slice(-6).toUpperCase()}{o.demo && <> <span className="pill pill-off">demo</span></>}</td>
                    <td>{dateTime(o.placedAt)}</td>
                    <td>{Math.round(o.etaMinutes)} min ({Math.round(o.lowMinutes)} to {Math.round(o.highMinutes)})</td>
                    <td>{min(o.actualMinutes)}</td>
                    <td>{difference(o.errorMinutes)}</td>
                    <td>{o.inputSources.weather}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}
