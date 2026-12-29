import { useRef, useState } from "react";
import { CheckCircle, DownloadSimple, FileCsv, UploadSimple, X } from "@phosphor-icons/react";
import PageHead, { readable } from "../components/PageHead.jsx";
import { Skeleton } from "../components/Charts.jsx";
import { getTemplate, listUploads, uploadData } from "../api/insights.js";
import { useAsync } from "../lib/useAsync.js";
import { STATUS_LABEL } from "../lib/status.js";
import { dateTime, download, money } from "../lib/format.js";
import { fileProblem, fileSize } from "../lib/insights.js";

const DATASETS = {
  menu_items: {
    label: "Menu items", text: "Adds dishes, or updates the ones that already exist under the same restaurant and name.",
    note: "Prices are in rupees. If a dish is listed twice, the last row is used.",
    columns: ["restaurant", "name", "price", "description", "dietary", "available"],
  },
  orders_history: {
    label: "Past orders", text: "Kept apart from live orders, for analysis only.",
    note: "Write times as 2026-11-14 19:30 (India time). Status is DELIVERED, CANCELLED or REJECTED. Totals are in rupees.",
    columns: ["order_id", "restaurant", "ordered_at", "items", "total", "status", "delivery_minutes"],
  },
};

const RUPEES = ["price", "total"];

export default function DataUpload() {
  const [dataset, setDataset] = useState("menu_items");
  const [file, setFile] = useState(null);
  const [over, setOver] = useState(false);
  const [progress, setProgress] = useState(null); // 0..1 while a file is on its way
  const [problem, setProblem] = useState(null);
  const [result, setResult] = useState(null);
  const input = useRef(null);
  const past = useAsync(listUploads, []);
  const busy = progress !== null;

  function choose(next) {
    if (!next || busy) return;
    const wrong = fileProblem(next);
    setProblem(wrong || null); setResult(null); setFile(wrong ? null : next);
  }
  const clear = () => { setFile(null); setProblem(null); input.current?.focus(); };

  async function upload(e) {
    e.preventDefault();
    setProgress(0); setProblem(null); setResult(null);
    try {
      setResult(await uploadData(file, dataset, setProgress));
      setFile(null); past.refresh();
    } catch (err) { setProblem(err.message); }
    finally { setProgress(null); }
  }

  async function template() {
    setProblem(null);
    try { download(`${dataset}-template.csv`, await getTemplate(dataset)); }
    catch (e) { setProblem(`The template didn't download. ${e.message}`); }
  }

  return (
    <>
      <PageHead title="Data upload" text="Bring in menus or past orders from a CSV or Excel file. Every row is checked before it is saved." />
      <form className="panel upload" onSubmit={upload}>
        <fieldset disabled={busy}>
          <legend>What is in the file?</legend>
          <div className="choices">
            {Object.entries(DATASETS).map(([key, d]) => (
              <label key={key} className="choice">
                <input type="radio" name="dataset" value={key} checked={dataset === key} onChange={() => { setDataset(key); setResult(null); }} />
                <span><strong>{d.label}</strong>{d.text}</span>
              </label>
            ))}
          </div>
        </fieldset>
        <div className="columns">
          <p>Columns: {DATASETS[dataset].columns.map((c) => <code key={c}>{c}</code>)}<span className="columns-note">{DATASETS[dataset].note}</span></p>
          <button type="button" className="btn" onClick={template}><DownloadSimple size={18} aria-hidden="true" />Download template</button>
        </div>

        <label className={over ? "drop over" : "drop"}
          onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
          onDrop={(e) => { e.preventDefault(); setOver(false); choose(e.dataTransfer.files[0]); }}>
          <input ref={input} type="file" accept=".csv,.xlsx" disabled={busy} aria-describedby="drop-help"
            onChange={(e) => { choose(e.target.files[0]); e.target.value = ""; }} />
          <span className="drop-mark" aria-hidden="true"><UploadSimple size={26} weight="bold" /></span>
          <strong>Drop a file here, or <u>choose one</u></strong>
          <span id="drop-help">CSV or Excel (.xlsx), up to 4 MB and 5,000 rows</span>
        </label>

        {problem && <div className="alert" role="alert">{problem}</div>}
        {file && (
          <div className="chosen">
            <FileCsv size={28} aria-hidden="true" />
            <div><strong>{file.name}</strong><span>{fileSize(file.size)}</span></div>
            {busy ? <Sending value={progress} /> : (
              <>
                <button type="button" className="icon-btn" aria-label={`Remove ${file.name}`} onClick={clear}><X size={18} weight="bold" /></button>
                <button className="btn btn-primary">Upload file</button>
              </>
            )}
          </div>
        )}
      </form>

      <div aria-live="polite">{result && <Result key={result.uploadId} result={result} />}</div>

      <h2>Past uploads</h2>
      {past.error && <div className="alert" role="alert">{past.error.message} <button className="btn" onClick={past.reload}>Try again</button></div>}
      {past.loading && !past.data && <div className="panel"><Skeleton height={40} /><Skeleton height={40} /></div>}
      {past.data && (past.data.length ? (
        <Table name="Past uploads" head={["File", "Contents", "Rows", "Saved", "Rejected", "Duplicates", "Uploaded"]}
          rows={past.data.map((u) => [<strong>{u.filename}</strong>, DATASETS[u.dataset]?.label ?? u.dataset, u.rowsTotal, u.rowsAccepted,
            u.rowsRejected ? <span className="pill pill-bad">{u.rowsRejected}</span> : 0, u.duplicatesRemoved, dateTime(u.createdAt)])} />
      ) : <p className="empty-board">Nothing uploaded yet. Files you upload are listed here with their results.</p>)}
    </>
  );
}

function Sending({ value }) {
  const percent = Math.round(value * 100);
  return (
    <div className="sending">
      <span>{percent < 100 ? `Uploading, ${percent}%` : "Checking rows…"}</span>
      {percent < 100
        ? <div className="f-bar" role="progressbar" aria-label="Upload" aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100}><span className="fill" style={{ width: `${percent}%` }} /></div>
        : <div className="working" role="status" aria-label="Checking rows" />}
    </div>
  );
}

function Result({ result: r }) {
  const parts = [["Saved", r.rowsAccepted, "ok"], ["Rejected", r.rowsRejected, "bad"], ["Duplicates removed", r.duplicatesRemoved, "dup"]];
  const columns = Object.keys(r.preview?.[0] ?? {});
  return (
    <section className="result">
      <h2>{r.rowsAccepted > 0 && <CheckCircle size={24} weight="fill" aria-hidden="true" />}
        {r.rowsAccepted ? `${r.rowsAccepted} of ${r.rowsTotal} rows saved` : "No rows were saved"}</h2>
      <p className="hint">{r.filename}, {(DATASETS[r.dataset]?.label ?? r.dataset).toLowerCase()}</p>
      <div className="split" aria-hidden="true">{parts.map(([k, n, tone]) => n > 0 && <span key={k} className={`split-${tone}`} style={{ flexGrow: n }} />)}</div>
      <dl className="split-key">{parts.map(([k, n, tone]) => <div key={k}><dt><i className={`split-${tone}`} aria-hidden="true" />{k}</dt><dd>{n}</dd></div>)}</dl>

      {r.errors?.length > 0 && (
        <>
          <h3>Rows to fix</h3>
          <p className="hint">{r.rowsRejected > r.errors.length ? `The first ${r.errors.length} problems.` : "Correct these in your file, then upload it again."}</p>
          <Table name="Rows to fix" head={["Row", "Column", "Problem"]} rows={r.errors.map((e) => [e.row, e.column ? <code>{e.column}</code> : "Whole row", e.message])} />
        </>
      )}
      {columns.length > 0 && (
        <>
          <h3>Preview</h3>
          <Table name="Preview of saved rows" head={columns.map(readable)} rows={r.preview.map((row) => columns.map((c) => cell(row[c], c)))} />
        </>
      )}
    </section>
  );
}

// Unlike the rest of the API, uploaded prices and totals stay in rupees.
const cell = (v, column) => (v == null || v === "" ? "" : column === "ordered_at" ? dateTime(v) : column === "status" ? STATUS_LABEL[v] ?? v : RUPEES.includes(column) ? money(Number(v) * 100) : typeof v === "boolean" ? (v ? "Yes" : "No") : typeof v === "object" ? JSON.stringify(v) : String(v));

const Table = ({ name, head, rows }) => (
  <div className="table-wrap">
    <div className="scroll" tabIndex={0} role="region" aria-label={name}>
      <table>
        <thead><tr>{head.map((h) => <th key={h}>{h}</th>)}</tr></thead>
        <tbody>{rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}>{c}</td>)}</tr>)}</tbody>
      </table>
    </div>
  </div>
);
