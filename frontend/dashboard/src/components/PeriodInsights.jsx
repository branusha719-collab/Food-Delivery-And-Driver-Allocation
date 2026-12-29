import { useState } from "react";
import { Printer } from "@phosphor-icons/react";
import PageHead from "./PageHead.jsx";
import { OrdersByHour, RankList, SalesByDay, Skeleton } from "./Charts.jsx";
import { getOverview } from "../api/insights.js";
import { useAsync } from "../lib/useAsync.js";
import { dayLabel, fillDays, hourLabel, peak } from "../lib/insights.js";
import { money } from "../lib/format.js";

const RANGES = [7, 30, 90];

/** Page heading with the period choice, then the figures for that period. */
export default function PeriodInsights({ title, text, admin, children }) {
  const [days, setDays] = useState(30);
  const { data, loading, error, reload } = useAsync(() => getOverview(days), [days]);

  return (
    <>
      <PageHead title={title} text={text}>
        <div className="head-tools">
          <div className="seg" role="group" aria-label="Period">
            {RANGES.map((d) => (
              <button key={d} className={days === d ? "on" : ""} aria-pressed={days === d} onClick={() => setDays(d)}>{d} days</button>
            ))}
          </div>
          <button className="btn btn-ghost" onClick={() => window.print()}><Printer size={18} aria-hidden="true" />Print</button>
        </div>
      </PageHead>
      {error && <div className="alert" role="alert">Couldn't load the figures. {error.message} <button className="btn" onClick={reload}>Try again</button></div>}
      {!error && !data && <Loading admin={admin} />}
      {data && <div className={loading ? "period updating" : "period"} aria-busy={loading}><Figures data={data} admin={admin} /></div>}
      {children}
    </>
  );
}

export function Totals({ totals: t }) {
  const items = [
    ["Sales", money(t.revenuePaise), "from delivered orders"],
    ["Orders", t.orders],
    ["Delivered", t.delivered],
    ["Cancelled or rejected", t.cancelled + t.rejected],
    ["Average delivery", t.avgDeliveryMin == null ? "No data" : `${Math.round(t.avgDeliveryMin)} min`, t.latePct == null ? null : `${Math.round(t.latePct)}% took over 45 min`],
  ];
  return (
    <dl className="stats">
      {items.map(([label, value, note]) => <div key={label}><dt>{label}</dt><dd>{value}{note && <small>{note}</small>}</dd></div>)}
    </dl>
  );
}

function Figures({ data, admin }) {
  const { totals } = data;
  if (!totals.orders) {
    return <section className="start"><h2>No orders in the last {data.days} days</h2><p>Sales, busy hours and best sellers appear here as soon as orders come in. Try a longer period to look further back.</p></section>;
  }
  const byDay = fillDays(data.byDay, data.days);
  const bestDay = peak(byDay, "revenuePaise");
  const busiest = peak(data.byHour, "orders");
  return (
    <>
      <Totals totals={totals} />
      <div className="grid grid-main">
        <section>
          <h2>Sales by day</h2>
          <p className="hint">{bestDay ? `Best day: ${dayLabel(bestDay.date)}, ${money(bestDay.revenuePaise)}.` : "No delivered orders in this period yet."}</p>
          <SalesByDay rows={byDay} />
        </section>
        <section>
          <h2>Orders by hour</h2>
          <p className="hint">{busiest ? `Busiest from ${hourLabel(busiest.hour)} to ${hourLabel((busiest.hour + 1) % 24)}.` : "No orders in this period yet."}</p>
          <OrdersByHour rows={data.byHour} />
        </section>
      </div>
      <div className={admin ? "grid grid-3" : "grid"}>
        <section>
          <h2>Top items</h2>
          <p className="hint">From delivered orders.</p>
          <RankList empty="No items sold in this period." rows={data.topItems.map((i) => ({ name: i.name, value: i.quantity, text: `${i.quantity} sold`, note: money(i.revenuePaise) }))} />
        </section>
        {admin && (
          <>
            <section>
              <h2>Top restaurants</h2>
              <p className="hint">By sales from delivered orders.</p>
              <RankList empty="No restaurant has sales in this period." rows={data.topRestaurants.map((r) => ({ name: r.name, value: r.revenuePaise, text: money(r.revenuePaise), note: `${r.orders} order${r.orders === 1 ? "" : "s"}` }))} />
            </section>
            <section>
              <h2>Drivers</h2>
              <p className="hint">By completed deliveries.</p>
              <RankList empty="No deliveries completed in this period." rows={data.drivers.map((d) => ({ name: d.name, value: d.delivered, text: `${d.delivered} delivered`, note: d.avgDeliveryMin == null ? "No delivery times yet" : `${Math.round(d.avgDeliveryMin)} min on average` }))} />
            </section>
          </>
        )}
      </div>
    </>
  );
}

const Loading = ({ admin }) => (
  <div role="status" aria-label="Loading figures">
    <div className="stats">{Array.from({ length: 5 }, (_, i) => <div key={i}><Skeleton width="60%" /><Skeleton height={32} width="45%" /></div>)}</div>
    <div className="grid grid-main">{[0, 1].map((i) => <section key={i}><Skeleton height={20} width="35%" /><Skeleton height={260} /></section>)}</div>
    <div className={admin ? "grid grid-3" : "grid"}>{Array.from({ length: admin ? 3 : 1 }, (_, i) => <section key={i}><Skeleton height={20} width="40%" /><Skeleton height={150} /></section>)}</div>
  </div>
);
