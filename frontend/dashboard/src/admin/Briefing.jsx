import PageHead from "../components/PageHead.jsx";
import { useState } from "react";
import { request } from "../api/client.js";
import { MODEL_NOTICE, sourceLabel, tidyBriefing } from "../lib/insights.js";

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
      {busy && <div className="working" role="status" aria-label="Writing the briefing" />}
      {!data && !busy && !error && (
        <section className="start">
          <h2>What needs attention right now?</h2>
          <p>The briefing reads live order and driver counts and the busy areas from our simulated data, then suggests what to do next. The figures come from the database, not from the AI.</p>
        </section>
      )}
      {data && (
        <section>
          <h2>Summary</h2>
          <p className="lead">{tidyBriefing(data.summary)}</p>
          <h2>Recommended actions</h2>
          <ol className="steps">{data.recommendations.map((r) => <li key={r}>{tidyBriefing(r)}</li>)}</ol>
          <p className="source">Written by: {sourceLabel(data.providerUsed)}. {MODEL_NOTICE}</p>
        </section>
      )}
    </>
  );
}
