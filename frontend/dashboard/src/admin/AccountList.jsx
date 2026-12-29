import { useState } from "react";
import { request, toPage } from "../api/client.js";
import { useAsync } from "../lib/useAsync.js";
import DataTable from "../components/DataTable.jsx";
import PageHead from "../components/PageHead.jsx";
import { useAuth } from "../auth/AuthContext.jsx";

// Shared by the Users and Drivers screens. Blocking goes through /api/users for both.
export default function AccountList({ title, text, path, params, columns, filters }) {
  const { user: me } = useAuth();
  const [page, setPage] = useState(1);
  const [problem, setProblem] = useState(null);
  const [busy, setBusy] = useState(false);
  const query = JSON.stringify({ ...params, page, limit: 10 });
  const { data, loading, error, reload } = useAsync(
    async () => toPage(await request(path, { params: JSON.parse(query) }), page, 10),
    [path, query]
  );

  async function toggle(u) {
    const active = u.isActive === false;
    if (!active && !window.confirm(`Block ${u.name}? They won't be able to sign in.`)) return;
    setProblem(null); setBusy(true);
    try { await request(`/api/users/${u.id}`, { method: "PUT", body: { isActive: active } }); reload(); }
    catch (e) { setProblem(e.message); }
    finally { setBusy(false); }
  }

  const all = [
    { key: "name", label: "Name" },
    { key: "email", label: "Email" },
    ...columns,
    { key: "isActive", label: "Status", render: (u) => <span className={u.isActive === false ? "pill pill-bad" : "pill pill-ok"}>{u.isActive === false ? "Blocked" : "Active"}</span> },
    { key: "act", label: "Action", render: (u) => u.id === me?.id ? <span className="you">This is you</span> : <button className="btn btn-ghost" disabled={busy} aria-label={`${u.isActive === false ? "Unblock" : "Block"} ${u.name}`} onClick={() => toggle(u)}>{u.isActive === false ? "Unblock" : "Block"}</button> },
  ];

  return (
    <>
      <PageHead title={title} text={text} />
      {filters?.(() => setPage(1))}
      {problem && <div className="alert" role="alert">{problem}</div>}
      <DataTable columns={all} rows={data?.items ?? []} total={data?.total ?? 0} page={page} pageSize={10}
        onSort={() => {}} onPage={setPage} loading={loading} error={error} onRetry={reload} empty="No accounts yet." />
    </>
  );
}
