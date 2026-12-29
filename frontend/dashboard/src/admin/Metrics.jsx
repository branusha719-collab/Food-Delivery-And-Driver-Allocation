import { getOrderSummary } from "../api/orders.js";
import PeriodInsights from "../components/PeriodInsights.jsx";
import { useAsync } from "../lib/useAsync.js";
import { ALL_STATUSES, IN_PROGRESS, STATUS_LABEL } from "../lib/status.js";

export default function Metrics() {
  return (
    <PeriodInsights admin title="Overview" text="Sales, busy hours and who is delivering, across every restaurant.">
      <Stages />
    </PeriodInsights>
  );
}

/** Every order ever placed, by the stage it is at now. Refreshes on its own. */
function Stages() {
  const { data, error, reload } = useAsync(() => getOrderSummary(), [], { interval: 30000 });
  if (error && !data) return <div className="alert" role="alert">Couldn't load orders by stage. {error.message} <button className="btn" onClick={reload}>Try again</button></div>;
  if (!data) return null;

  const count = (s) => data.byStatus?.[s]?.count ?? 0;
  const open = IN_PROGRESS.reduce((n, s) => n + count(s), 0);
  const max = Math.max(1, ...ALL_STATUSES.map(count));
  return (
    <section aria-labelledby="funnel">
      <h2 id="funnel">Orders by stage, all time</h2>
      <p className="hint">{open ? `${open} in progress right now.` : "Nothing in progress right now."} Updates every 30 seconds.</p>
      <ol className="funnel">
        {ALL_STATUSES.map((s) => (
          <li key={s}>
            <span className="f-label">{STATUS_LABEL[s]}</span>
            <span className="f-bar"><span style={{ width: `${(count(s) / max) * 100}%` }} className={`fill fill-${s.toLowerCase()}`} /></span>
            <span className="f-val">{count(s)}</span>
          </li>
        ))}
      </ol>
    </section>
  );
}
