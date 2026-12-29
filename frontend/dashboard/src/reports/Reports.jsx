import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { CheckCircle, DownloadSimple, FileText, Lightbulb, Warning } from "@phosphor-icons/react";
import PageHead from "../components/PageHead.jsx";
import { SalesByDay, Skeleton } from "../components/Charts.jsx";
import { Totals } from "../components/PeriodInsights.jsx";
import { createReport, getReport, getReportPdf, listReports } from "../api/insights.js";
import { useAsync } from "../lib/useAsync.js";
import { dateTime, download } from "../lib/format.js";
import { dayLabel, sourceLabel } from "../lib/insights.js";

const day = (value) => dayLabel(String(value).slice(0, 10));
const period = (r) => (day(r.periodStart) === day(r.periodEnd) ? day(r.periodStart) : `${day(r.periodStart)} to ${day(r.periodEnd)}`);

// Used by the admin (every restaurant) and by a restaurant (its own data). The backend decides which.
export default function Reports() {
  const [params, setParams] = useSearchParams();
  const id = params.get("id");
  const list = useAsync(listReports, []);
  const [made, setMade] = useState(null); // the report just written, so it isn't fetched again
  const [writing, setWriting] = useState("");
  const [error, setError] = useState(null);

  async function write(type) {
    setWriting(type); setError(null);
    try {
      const report = await createReport(type);
      setMade(report); setParams({ id: report.id }); list.refresh();
    } catch (e) { setError(e.message); }
    finally { setWriting(""); }
  }

  const items = list.data ?? [];
  return (
    <>
      <PageHead title="Reports" text="A written summary of today so far, or of the last 7 days, with problems and next steps.">
        <div className="head-tools">
          <button className="btn btn-ghost" disabled={Boolean(writing)} onClick={() => write("daily")}>{writing === "daily" ? "Writing…" : "Write daily report"}</button>
          <button className="btn btn-primary" disabled={Boolean(writing)} onClick={() => write("weekly")}>{writing === "weekly" ? "Writing…" : "Write weekly report"}</button>
        </div>
      </PageHead>
      {error && <div className="alert" role="alert">The report wasn't written. {error}</div>}
      {writing && <div className="working" role="status" aria-label={`Writing the ${writing} report`} />}

      <div className="report-layout">
        <section className="report-list" aria-labelledby="past">
          <h2 id="past">Past reports</h2>
          {list.error && <div className="alert" role="alert">{list.error.message} <button className="btn" onClick={list.reload}>Try again</button></div>}
          {list.loading && !list.data && [0, 1, 2].map((i) => <Skeleton key={i} height={52} />)}
          {list.data && !items.length && <p className="empty-note">None yet. Reports you write are kept here.</p>}
          <ul>
            {items.map((r) => (
              <li key={r.id}>
                <button aria-current={r.id === id ? "true" : undefined} onClick={() => setParams({ id: r.id })}>
                  <FileText size={20} aria-hidden="true" /><span><strong>{r.title}</strong>{dateTime(r.generatedAt)}</span>
                </button>
              </li>
            ))}
          </ul>
        </section>
        {id ? <Report key={id} id={id} ready={made?.id === id ? made : null} /> : (
          <section className="start">
            <h2>{items.length ? "Pick a report to read" : "Write your first report"}</h2>
            <p>A report takes the order figures from the database, then explains what went well, what went wrong and what to try next. You can download it as a PDF.</p>
          </section>
        )}
      </div>
    </>
  );
}

function Report({ id, ready }) {
  const { data: r, error, reload } = useAsync(() => (ready ? Promise.resolve(ready) : getReport(id)), [id]);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState(null);

  async function pdf() {
    setBusy(true); setProblem(null);
    try { download(`foodgy-${r.type}-report-${String(r.periodEnd).slice(0, 10)}.pdf`, await getReportPdf(id)); }
    catch (e) { setProblem(e.message); }
    finally { setBusy(false); }
  }

  if (error) return <section className="report"><div className="alert" role="alert">{error.message} <button className="btn" onClick={reload}>Try again</button></div></section>;
  if (!r) return <section className="report" role="status" aria-label="Opening the report"><Skeleton height={30} width="55%" /><Skeleton width="35%" /><Skeleton height={90} /><Skeleton height={240} /></section>;

  return (
    <article className="report">
      <header className="section-head">
        <div><h2>{r.title}</h2><p className="hint">{period(r)}. Written {dateTime(r.generatedAt)}.</p></div>
        <button className="btn" onClick={pdf} disabled={busy}><DownloadSimple size={18} aria-hidden="true" />{busy ? "Preparing PDF…" : "Download PDF"}</button>
      </header>
      {problem && <div className="alert" role="alert">The PDF didn't download. {problem}</div>}
      <p className="lead">{r.summary}</p>
      <dl className="origin">
        <div><dt>Wording</dt><dd>{sourceLabel(r.providerUsed)}</dd></div>
        <div><dt>Figures</dt><dd>Calculated from recorded orders</dd></div>
      </dl>
      {r.figures?.totals && <Totals totals={r.figures.totals} />}
      {r.type === "weekly" && r.figures?.byDay?.length > 1 && <><h3>Sales by day</h3><SalesByDay rows={r.figures.byDay} height={200} /></>}
      <div className="findings">
        <Findings title="Went well" icon={CheckCircle} tone="good" items={r.highlights} empty="Nothing stood out." />
        <Findings title="Problems" icon={Warning} tone="bad" items={r.problems} empty="No problems found." />
        <Findings title="Try next" icon={Lightbulb} tone="next" items={r.recommendations} empty="No suggestions this time." />
      </div>
    </article>
  );
}

const Findings = ({ title, icon: Icon, tone, items, empty }) => (
  <div className={`finding finding-${tone}`}>
    <h3><Icon size={20} weight="fill" aria-hidden="true" />{title}</h3>
    {items?.length ? <ul>{items.map((text) => <li key={text}>{text}</li>)}</ul> : <p>{empty}</p>}
  </div>
);
