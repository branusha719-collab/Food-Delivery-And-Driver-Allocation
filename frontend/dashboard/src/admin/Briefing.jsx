import { useState } from "react";
import { request } from "../api/client.js";

export default function Briefing() {
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  async function generate() {
    setBusy(true); setError(null);
    try { setData(await request("/api/genai/ops-briefing", { method: "POST", body: { includeHotspots: true } })); }
    catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }

  return (
    <>
      <h1>AI operations briefing</h1>
      <button className="btn btn-primary" onClick={generate} disabled={busy}>{busy ? "Generating…" : "Generate briefing"}</button>
      {error && <div className="alert" role="alert">{error}</div>}
      {data && (
        <section>
          <p>{data.summary}</p>
          <ul>{data.recommendations.map((r) => <li key={r}>{r}</li>)}</ul>
          <p className="muted">Source: {data.providerUsed}. {data.syntheticModelNotice}</p>
        </section>
      )}
    </>
  );
}
