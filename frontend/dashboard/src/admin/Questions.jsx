import { useState } from "react";
import { request } from "../api/client.js";
import { useAsync } from "../lib/useAsync.js";
import PageHead from "../components/PageHead.jsx";
import { PART_LABELS, QUESTION_TOPICS, scoreParts } from "../lib/fairness.js";
import { dateTime } from "../lib/format.js";

const POLL_MS = 15000;

/** Every driver the system compared, and what made up each score. A shorter bar is better. */
function Scores({ question }) {
  const { candidates, driverId } = question;
  if (!candidates.length) return <p className="empty-note">{question.summary || "This order was not decided by scores."}</p>;
  const longest = Math.max(...candidates.map((c) => c.score + (c.parts ? -c.parts.rating : 0)), 1);
  return (
    <div className="scores">
      {candidates.map((c, i) => (
        <div className="score-row" key={c.driverId}>
          <span><strong>{c.name}</strong><small>{[i === 0 && "Chosen", c.driverId === driverId && "Asked"].filter(Boolean).join(", ")}</small></span>
          <span className="score-bar" aria-hidden="true">
            {scoreParts(c).map((p) => <i key={p.name} className={`part-${p.name}`} style={{ width: `${(100 * p.value) / longest}%` }} />)}
          </span>
          <span>{c.pickupKm.toFixed(1)} km, {Math.round(c.pickupMinutes)} min{c.locationSource === "area" && " (area only)"}</span>
          <b>{c.score.toFixed(1)}</b>
        </div>
      ))}
      <p className="score-key">{Object.entries(PART_LABELS).map(([name, label]) => <span key={name}><i className={`part-${name}`} />{label}</span>)}
        <span>The lowest score gets the order. A high rating takes a little off.</span></p>
    </div>
  );
}

function Question({ question, onReplied }) {
  const [reply, setReply] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const closer = question.facts?.kmCloser;

  async function send(e) {
    e.preventDefault();
    setBusy(true); setError("");
    try {
      await request(`/api/admin/dispatch-questions/${question.id}/reply`, { method: "POST", body: { reply: reply.trim() } });
      await onReplied();
    } catch (err) { setError(err.message); }
    setBusy(false);
  }

  return (
    <section className="question">
      <header>
        <h2>{question.driverName}: {QUESTION_TOPICS[question.topic] ?? question.topic}</h2>
        <span className="muted">Order {question.orderId.slice(-6).toUpperCase()}, {dateTime(question.askedAt)}</span>
      </header>
      {question.note && <blockquote>{question.note}</blockquote>}
      <Scores question={question} />
      {closer != null && <p>{question.driverName} would have come first if they were <strong>{closer.toFixed(1)} km closer</strong>.</p>}
      {question.reply
        ? <p className="notice"><strong>Your team replied:</strong> {question.reply}</p>
        : (
          <form onSubmit={send}>
            <label>Reply to {question.driverName}
              <textarea required minLength={2} maxLength={500} rows={2} value={reply} onChange={(e) => setReply(e.target.value)} /></label>
            {error && <p className="error" role="alert">{error}</p>}
            <button className="btn btn-primary" disabled={busy}>Send reply</button>
          </form>
        )}
    </section>
  );
}

export default function Questions() {
  const [status, setStatus] = useState("OPEN");
  const { data, loading, error, reload, refresh } = useAsync(
    () => request("/api/admin/dispatch-questions", { params: { status, limit: 50 } }), [status], { interval: POLL_MS });
  return (
    <>
      <PageHead title="Driver questions" text="Drivers can see why an order went to them or to someone else, and question it here.">
        <div className="seg" role="group" aria-label="Which questions">
          {[["OPEN", "Waiting"], ["ANSWERED", "Answered"]].map(([id, label]) => (
            <button key={id} className={status === id ? "on" : ""} aria-pressed={status === id} onClick={() => setStatus(id)}>{label}</button>
          ))}
        </div>
      </PageHead>
      {error && <p className="notice" role="alert">{error.message} <button className="btn btn-small" onClick={reload}>Try again</button></p>}
      {loading && !data && <p className="empty-note">Loading questions…</p>}
      {data?.items.length === 0 && <p className="empty-board">{status === "OPEN" ? "No driver is waiting for a reply." : "No replies yet."}</p>}
      {data?.items.map((q) => <Question key={q.id} question={q} onReplied={refresh} />)}
    </>
  );
}
