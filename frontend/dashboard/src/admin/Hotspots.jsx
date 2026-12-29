import PageHead, { Cards } from "../components/PageHead.jsx";
import { Skeleton } from "../components/Charts.jsx";
import { MODEL_NOTICE } from "../lib/insights.js";
import { CartesianGrid, LabelList, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis } from "recharts";
import { request } from "../api/client.js";
import { useAsync } from "../lib/useAsync.js";

export default function Hotspots() {
  const { data, loading, error, reload } = useAsync(() => request("/api/ml/hotspots"), []);
  const head = <PageHead title="Demand hotspots" text={`Where orders go to and come from. ${MODEL_NOTICE}`} />;
  if (error) return <>{head}<div className="alert" role="alert">Couldn't load the hotspots. {error.message} <button className="btn" onClick={reload}>Try again</button></div></>;
  if (loading && !data) return <>{head}<div role="status" aria-label="Loading hotspots"><Skeleton height={90} /><Skeleton height={380} /></div></>;
  return (
    <>
      {head}
      <Cards items={[
        ["Delivery areas", data?.deliveryHotspots?.clusters?.length ?? 0],
        ["Pickup areas", data?.pickupHotspots?.clusters?.length ?? 0],
      ]} />
      <Plot title="Where orders are delivered" rows={data?.deliveryHotspots?.clusters ?? []} />
      <Plot title="Where orders are picked up" rows={data?.pickupHotspots?.clusters ?? []} />
    </>
  );
}

const TICK = { fill: "var(--muted)", fontSize: 13 };
// Room at the edges for the dots and their names.
const NORTH = [(low) => low - 0.02, (high) => high + 0.02];
const EAST = [(low) => low - 0.04, (high) => high + 0.04];

// Names go above and below in turn, so neighbours don't write over each other.
const AreaName = ({ x, y, width, height, value, index }) => (
  <text x={x + width / 2} y={index % 2 ? y + height + 14 : y - 6} textAnchor="middle" className="area-name">{value.split(" / ")[0]}</text>
);

const Tip = ({ active, payload }) => {
  const area = active && payload?.[0]?.payload;
  if (!area) return null;
  return (
    <div className="chart-tip">
      <strong>{area.nearest_bengaluru_zone}</strong>
      <span>{Math.round(area.order_share_pct)}% of orders</span>
      <span>{Math.round(area.density_orders_per_km2)} orders per km²</span>
    </div>
  );
};

function Plot({ title, rows }) {
  const areas = [...rows].sort((a, b) => a.centroid_lon - b.centroid_lon);
  return (
    <section>
      <h2>{title}</h2>
      <p className="hint">A bigger dot means more orders per km². Up is north, right is east.</p>
      <p className="sr-only">{areas.map((a) => `${a.nearest_bengaluru_zone}: ${Math.round(a.order_share_pct)}% of orders`).join(", ")}</p>
      <div aria-hidden="true"><ResponsiveContainer width="100%" height={320}>
        <ScatterChart margin={{ top: 8, right: 12, bottom: 4, left: 0 }}>
          <CartesianGrid stroke="var(--line)" />
          <XAxis type="number" dataKey="centroid_lon" name="Longitude" domain={EAST} tickFormatter={(v) => `${v.toFixed(2)}° E`} tick={TICK} minTickGap={16} />
          <YAxis type="number" dataKey="centroid_lat" name="Latitude" domain={NORTH} tickFormatter={(v) => `${v.toFixed(2)}° N`} tick={TICK} width={72} />
          <ZAxis type="number" dataKey="density_orders_per_km2" name="Orders per km²" range={[80, 600]} />
          <Tooltip content={<Tip />} />
          <Scatter data={areas} fill="var(--brand)" fillOpacity={0.7}>
            <LabelList dataKey="nearest_bengaluru_zone" content={AreaName} />
          </Scatter>
        </ScatterChart>
      </ResponsiveContainer></div>
    </section>
  );
}
