import { useState } from "react";
import AccountList from "./AccountList.jsx";
import { readable } from "../lib/format.js";

export default function Users() {
  const [role, setRole] = useState("");
  return (
    <AccountList
      title="Users"
      text="Every account. A blocked person can't sign in."
      path="/api/users"
      params={{ role }}
      columns={[{ key: "role", label: "Role", render: (u) => readable(u.role) }]}
      filters={(resetPage) => (
        <form className="filters" onSubmit={(e) => e.preventDefault()}>
          <label>Role
            <select value={role} onChange={(e) => { setRole(e.target.value); resetPage(); }}>
              <option value="">All roles</option>
              <option value="customer">Customer</option>
              <option value="restaurant">Restaurant</option>
              <option value="driver">Driver</option>
              <option value="admin">Admin</option>
            </select>
          </label>
        </form>
      )}
    />
  );
}
