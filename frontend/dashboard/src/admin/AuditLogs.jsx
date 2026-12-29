import { useState } from "react";
import { adminApi } from "../api/admin.js";
import { useAsync } from "../lib/useAsync.js";
import { useTable } from "../components/useTable.js";
import DataTable from "../components/DataTable.jsx";
import NotConnected from "../components/NotConnected.jsx";
import PageHead, { readable } from "../components/PageHead.jsx";
import { FEATURES } from "../config.js";
import { AUDIT_ACTIONS, actionLabel } from "../lib/insights.js";
import { dateTime, endOfDayIso, startOfDayIso } from "../lib/format.js";

const COLUMNS = [
  { key: "at", label: "When", sortable: true, render: (r) => dateTime(r.at) },
  { key: "actorName", label: "Who", sortable: true, render: (r) => <span className="actor"><strong>{r.who}</strong>{r.role && r.role !== "none" && <small>{readable(r.role)}</small>}</span> },
  { key: "action", label: "Action", sortable: true, render: (r) => <span className="pill">{r.action}</span> },
  { key: "target", label: "On", sortable: true },
  { key: "detail", label: "Detail", render: (r) => <span className="wrap">{r.detail}</span> },
];

export default function AuditLogs() {
  const t = useTable({ sort: "at", dir: "desc" });
  const [q, setQ] = useState("");
  const p = { ...t.state, from: startOfDayIso(t.state.from), to: endOfDayIso(t.state.to) };
  const { data, loading, error, reload } = useAsync(() => adminApi.audit(p), [JSON.stringify(p)]);
  const search = (e) => { e.preventDefault(); t.setFilter("q", q.trim()); };

  return (
    <>
      <PageHead title="Audit log" text="Who changed what, and when." />
      {!FEATURES.audit && <NotConnected what="Audit entries" endpoint="GET /api/admin/audit-logs" flag="VITE_ENABLE_AUDIT" />}
      <form className="filters" onSubmit={search} role="search">
        <label>Search<input maxLength={100} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Person or record" /></label>
        <label>Action<select value={t.state.action ?? ""} onChange={(e) => t.setFilter("action", e.target.value)}>
          <option value="">All actions</option>{AUDIT_ACTIONS.map((a) => <option key={a} value={a}>{actionLabel(a)}</option>)}</select></label>
        <label>From<input type="date" max={t.state.to || undefined} value={t.state.from ?? ""} onChange={(e) => t.setFilter("from", e.target.value)} /></label>
        <label>To<input type="date" min={t.state.from || undefined} value={t.state.to ?? ""} onChange={(e) => t.setFilter("to", e.target.value)} /></label>
        <button className="btn btn-primary">Search</button>
      </form>
      <DataTable columns={COLUMNS} rows={data?.items ?? []} total={data?.total ?? 0} page={t.state.page} pageSize={t.state.pageSize}
        sort={t.state.sort} dir={t.state.dir} onSort={t.toggleSort} onPage={t.setPage} loading={loading} error={error} onRetry={reload}
        empty={t.state.q || t.state.action || t.state.from || t.state.to ? "Nothing matches this search." : "No audit entries yet."} />
    </>
  );
}
