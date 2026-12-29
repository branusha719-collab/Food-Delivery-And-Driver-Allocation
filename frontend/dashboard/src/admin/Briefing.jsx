import PageHead from "../components/PageHead.jsx";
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
      <PageHead title="AI operations briefing" text="A summary of current operations with suggested actions.">
      <button className="btn btn-primary" onClick={generate} disabled={busy}>{busy ? "Generating…" : "Generate briefing"}</button>
      </PageHead>
      {error && <div className="alert" role="alert">{error}</div>}
      {data && (
        <section>
          <h2>Summary</h2>
          <p>{data.summary}</p>
          <h2>Recommended actions</h2>
          <ol className="steps">{data.recommendations.map((r) => <li key={r}>{r}</li>)}</ol>
          <p className="muted">Source: {data.providerUsed}. {data.syntheticModelNotice}</p>
        </section>
      )}
    </>
  );
}
