import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import Shell from "../components/Shell.jsx";
import RestaurantPicker from "./RestaurantPicker.jsx";
import { RESTAURANT_NAV } from "./MenuManager.jsx";
import { useRestaurant } from "./useRestaurant.js";
import { useAsync } from "../lib/useAsync.js";
import { listRestaurantOrders } from "../api/orders.js";
import { STATUS } from "../lib/status.js";
import { money } from "../lib/format.js";

export default function Analytics() {
  const { restaurant, select } = useRestaurant();
  return (
    <Shell title={restaurant?.name ?? "Analytics"} nav={RESTAURANT_NAV}>
      {restaurant ? <Charts key={restaurant.id} id={restaurant.id} /> : <RestaurantPicker onSelect={select} />}
    </Shell>
  );
}

function Charts({ id }) {
  const { data, loading, error } = useAsync(
    () => listRestaurantOrders(id, { table: { page: 1, pageSize: 100, sort: "createdAt", dir: "desc" }, filters: { status: STATUS.DELIVERED } }),
    [id]
  );
  if (error) return <div className="alert" role="alert">{error.message}</div>;
  if (loading && !data) return <p className="muted">Loading analytics…</p>;

  const days = {};
  const items = {};
  [...(data?.items ?? [])].reverse().forEach((o) => {
    const day = new Date(o.createdAt).toLocaleDateString("en-IN", { day: "2-digit", month: "short" });
    days[day] = (days[day] ?? 0) + o.totalAmount / 100;
    o.items.forEach((i) => { items[i.name] = (items[i.name] ?? 0) + i.quantity; });
  });
  // Minutes from PREPARING to READY, for orders that recorded both.
  const prep = (data?.items ?? []).flatMap((o) => {
    const at = (s) => o.statusHistory?.find((h) => h.status === s)?.at;
    return at("PREPARING") && at("READY") ? [(new Date(at("READY")) - new Date(at("PREPARING"))) / 60000] : [];
  });
  const avgPrep = prep.length ? (prep.reduce((a, b) => a + b, 0) / prep.length).toFixed(1) : null;
  const sales = Object.entries(days).map(([name, value]) => ({ name, value }));
  const top = Object.entries(items).map(([name, value]) => ({ name, value })).sort((a, b) => b.value - a.value).slice(0, 5);
  const total = (data?.items ?? []).reduce((n, o) => n + o.totalAmount, 0);

  return (
    <>
      <h1>Analytics</h1>
      <p className="muted">Latest {data?.items.length ?? 0} delivered orders, worth {money(total)}.</p>
      <p>Average preparation time: {avgPrep ? `${avgPrep} min (${prep.length} orders)` : "no data yet"}</p>
      <button className="btn btn-ghost" onClick={() => window.print()}>Print / Save as PDF</button>
      <Chart title="Sales by day (₹)" rows={sales} />
      <Chart title="Top items (quantity)" rows={top} />
    </>
  );
}

function Chart({ title, rows }) {
  return (
    <section>
      <h2>{title}</h2>
      {rows.length ? (
        <ResponsiveContainer width="100%" height={260}>
          <BarChart data={rows}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis dataKey="name" />
            <YAxis />
            <Tooltip />
            <Bar dataKey="value" fill="var(--brand)" maxBarSize={72} radius={[8, 8, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      ) : <p className="muted">No delivered orders yet.</p>}
    </section>
  );
}
