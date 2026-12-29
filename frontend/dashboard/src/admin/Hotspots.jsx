import PageHead, { Cards } from "../components/PageHead.jsx";
import { CartesianGrid, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis } from "recharts";
import { request } from "../api/client.js";
import { useAsync } from "../lib/useAsync.js";

export default function Hotspots() {
  const { data, loading, error } = useAsync(() => request("/api/ml/hotspots"), []);
  if (error) return <div className="alert" role="alert">{error.message}</div>;
  if (loading && !data) return <p className="muted">Loading hotspots…</p>;
  return (
    <>
      <PageHead title="Demand hotspots" text={data?.syntheticModelNotice} />
      <Cards items={[
        ["Delivery clusters", data?.deliveryHotspots?.clusters?.length ?? 0],
        ["Pickup clusters", data?.pickupHotspots?.clusters?.length ?? 0],
      ]} />
      <Plot title="Delivery" rows={data?.deliveryHotspots?.clusters ?? []} />
      <Plot title="Pickup" rows={data?.pickupHotspots?.clusters ?? []} />
    </>
  );
}

function Plot({ title, rows }) {
  return (
    <section>
      <h2>{title} clusters (bigger dot = denser)</h2>
      <ResponsiveContainer width="100%" height={320}>
        <ScatterChart>
          <CartesianGrid />
          <XAxis type="number" dataKey="centroid_lon" name="Longitude" domain={["auto", "auto"]} />
          <YAxis type="number" dataKey="centroid_lat" name="Latitude" domain={["auto", "auto"]} />
          <ZAxis type="number" dataKey="density_orders_per_km2" name="Orders per km²" range={[80, 600]} />
          <Tooltip />
          <Scatter data={rows} fill="var(--brand)" fillOpacity={0.7} />
        </ScatterChart>
      </ResponsiveContainer>
    </section>
  );
}
