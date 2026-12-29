import { useState } from "react";
import AccountList from "./AccountList.jsx";

export default function Users() {
  const [role, setRole] = useState("");
  return (
    <AccountList
      title="Users"
      path="/api/users"
      params={{ role }}
      columns={[{ key: "role", label: "Role" }]}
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
