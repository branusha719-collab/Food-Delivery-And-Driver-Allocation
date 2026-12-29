import { useState } from "react";
import { request, toPage } from "../api/client.js";
import { useAsync } from "../lib/useAsync.js";
import DataTable from "../components/DataTable.jsx";

// Shared by the Users and Drivers screens. Blocking goes through /api/users for both.
export default function AccountList({ title, path, params, columns, filters }) {
  const [page, setPage] = useState(1);
  const [problem, setProblem] = useState(null);
  const query = JSON.stringify({ ...params, page, limit: 10 });
  const { data, loading, error, reload } = useAsync(
    async () => toPage(await request(path, { params: JSON.parse(query) }), page, 10),
    [path, query]
  );

  async function toggle(u) {
    const active = u.isActive === false;
    if (!active && !window.confirm(`Block ${u.name}? They won't be able to sign in.`)) return;
    setProblem(null);
    try { await request(`/api/users/${u.id}`, { method: "PUT", body: { isActive: active } }); reload(); }
    catch (e) { setProblem(e.message); }
  }

  const all = [
    { key: "name", label: "Name" },
    { key: "email", label: "Email" },
    ...columns,
    { key: "isActive", label: "Status", render: (u) => (u.isActive === false ? "Blocked" : "Active") },
    { key: "act", label: "Action", render: (u) => <button className="btn btn-ghost" onClick={() => toggle(u)}>{u.isActive === false ? "Unblock" : "Block"}</button> },
  ];

  return (
    <>
      <h1>{title}</h1>
      {filters?.(() => setPage(1))}
      {problem && <div className="alert" role="alert">{problem}</div>}
      <DataTable columns={all} rows={data?.items ?? []} total={data?.total ?? 0} page={page} pageSize={10}
        onSort={() => {}} onPage={setPage} loading={loading} error={error} empty="No accounts yet." />
    </>
  );
}
