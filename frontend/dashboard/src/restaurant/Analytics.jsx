import { useState } from "react";
import { Sparkle } from "@phosphor-icons/react";
import PeriodInsights from "../components/PeriodInsights.jsx";
import OwnShell from "./OwnShell.jsx";
import { writeContent } from "../api/insights.js";
import { sourceLabel, tidyAnswer } from "../lib/insights.js";

export default function Analytics() {
  return (
    <OwnShell>
      <PeriodInsights title="Analytics" text="How your kitchen is selling, and when it gets busy.">
        <ReviewSummary />
      </PeriodInsights>
    </OwnShell>
  );
}

function ReviewSummary() {
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  async function write() {
    setBusy(true); setError(null);
    try { setData(await writeContent({ kind: "review_summary" })); }
    catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }

  return (
    <section className="reviews" aria-labelledby="reviews">
      <div className="section-head">
        <div><h2 id="reviews">What customers say</h2><p className="hint">A short summary of your reviews.</p></div>
        <button className="btn" onClick={write} disabled={busy}><Sparkle size={18} aria-hidden="true" />{busy ? "Reading reviews…" : data ? "Summarise again" : "Summarise reviews"}</button>
      </div>
      {busy && <div className="working" role="status" aria-label="Reading your reviews" />}
      {error && <div className="alert" role="alert">{error}</div>}
      {data && (
        <div aria-live="polite">
          <p className="lead">{tidyAnswer(data.text)}</p>
          {data.points?.length > 0 && <ul className="points">{data.points.map((p) => <li key={p}>{p}</li>)}</ul>}
          <p className="source">Written by: {sourceLabel(data.providerUsed)}</p>
        </div>
      )}
    </section>
  );
}
