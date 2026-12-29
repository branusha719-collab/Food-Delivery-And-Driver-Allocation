import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { dayLabel, hourLabel } from "../lib/insights.js";
import { money } from "../lib/format.js";

const still = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const short = new Intl.NumberFormat("en-IN", { notation: "compact", maximumFractionDigits: 1 });
const TICK = { fill: "var(--muted)", fontSize: 13 };

const Tip = ({ active, payload, title, lines }) => {
  const row = active && payload?.[0]?.payload;
  if (!row) return null;
  return <div className="chart-tip"><strong>{title(row)}</strong>{lines(row).map((l) => <span key={l}>{l}</span>)}</div>;
};

function Bars({ rows, x, y, xTick, yTick, tip, name, height = 260 }) {
  return (
    <figure className="chart" aria-label={name}>
      <ResponsiveContainer width="100%" height={height}>
        <BarChart data={rows} margin={{ top: 8, right: 4, left: 0, bottom: 0 }} barCategoryGap={rows.length > 40 ? 1 : "22%"} accessibilityLayer>
          <CartesianGrid vertical={false} stroke="var(--line)" />
          <XAxis dataKey={x} tickFormatter={xTick} tick={TICK} tickLine={false} axisLine={{ stroke: "var(--line)" }} minTickGap={18} interval="preserveStartEnd" />
          <YAxis tickFormatter={yTick} tick={TICK} tickLine={false} axisLine={false} width={56} allowDecimals={false} />
          <Tooltip content={<Tip {...tip} />} cursor={{ fill: "var(--off-bg)" }} />
          <Bar dataKey={y} fill="var(--brand)" radius={[4, 4, 0, 0]} maxBarSize={44} isAnimationActive={!still()} animationDuration={700} />
        </BarChart>
      </ResponsiveContainer>
    </figure>
  );
}

const orders = (n) => `${n} order${n === 1 ? "" : "s"}`;

export const SalesByDay = ({ rows, height }) => (!rows.some((r) => r.revenuePaise) ? <Empty>The chart appears after the first delivered order.</Empty> : (
  <>
    <Bars name="Sales by day in rupees" rows={rows} x="date" y="revenuePaise" xTick={dayLabel} yTick={(v) => `₹${short.format(v / 100)}`} height={height}
      tip={{ title: (r) => dayLabel(r.date), lines: (r) => [money(r.revenuePaise), orders(r.orders)] }} />
    <Numbers head={["Day", "Orders", "Sales"]} rows={rows.filter((r) => r.orders).map((r) => [dayLabel(r.date), r.orders, money(r.revenuePaise)])} />
  </>
));

export const OrdersByHour = ({ rows, height }) => (
  <>
    <Bars name="Orders by hour of the day" rows={rows} x="hour" y="orders" xTick={hourLabel} yTick={(v) => short.format(v)} height={height}
      tip={{ title: (r) => `${hourLabel(r.hour)} to ${hourLabel((r.hour + 1) % 24)}`, lines: (r) => [orders(r.orders)] }} />
    <Numbers head={["Hour", "Orders"]} rows={rows.filter((r) => r.orders).map((r) => [hourLabel(r.hour), r.orders])} />
  </>
);

/** The same figures as text, for anyone who can't read them off the bars. */
const Numbers = ({ head, rows }) => (
  <details className="numbers">
    <summary>Show the numbers</summary>
    <div className="scroll" tabIndex={0} role="region" aria-label="Chart figures">
      <table>
        <thead><tr>{head.map((h) => <th key={h}>{h}</th>)}</tr></thead>
        <tbody>{rows.map((r) => <tr key={r[0]}>{r.map((c, i) => <td key={i}>{c}</td>)}</tr>)}</tbody>
      </table>
    </div>
  </details>
);

/** A ranking. `value` sets the bar length, `text` is what people read. */
export function RankList({ rows, empty }) {
  if (!rows.length) return <Empty>{empty}</Empty>;
  const max = Math.max(...rows.map((r) => r.value)) || 1;
  return (
    <ol className="ranks">
      {rows.map((r, i) => (
        <li key={`${r.name}-${i}`}>
          <span className="rank-name">{r.name}</span>
          <span className="rank-text">{r.text}</span>
          <span className="f-bar" aria-hidden="true"><span className="fill" style={{ width: `${(r.value / max) * 100}%`, animationDelay: `${i * 50}ms` }} /></span>
          {r.note && <small>{r.note}</small>}
        </li>
      ))}
    </ol>
  );
}

export const Empty = ({ children }) => <p className="empty-note">{children}</p>;
export const Skeleton = ({ height = 16, width }) => <div className="skeleton" style={{ height, width }} />;
