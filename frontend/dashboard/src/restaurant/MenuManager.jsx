import { useState } from "react";
import Shell from "../components/Shell.jsx";
import RestaurantPicker from "./RestaurantPicker.jsx";
import { useRestaurant } from "./useRestaurant.js";
import { useAsync } from "../lib/useAsync.js";
import { request } from "../api/client.js";

const EMPTY = { name: "", price: "", description: "", dietary: "", image: "", available: true };
export const RESTAURANT_NAV = [{ to: "/restaurant", label: "Orders", end: true }, { to: "/restaurant/menu", label: "Menu" }, { to: "/restaurant/analytics", label: "Analytics" }];

export default function MenuManager() {
  const { restaurant, select } = useRestaurant();
  return (
    <Shell title={restaurant?.name ?? "Menu"} nav={RESTAURANT_NAV}>
      {restaurant ? <Menu key={restaurant.id} restaurantId={restaurant.id} /> : <RestaurantPicker onSelect={select} />}
    </Shell>
  );
}

function Menu({ restaurantId }) {
  const path = `/api/records/restaurants/${restaurantId}/menu-items`;
  const { data, loading, error, reload } = useAsync(() => request(path), [path]);
  const [form, setForm] = useState(EMPTY);
  const [editing, setEditing] = useState(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState(null);

  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });
  const reset = () => { setForm(EMPTY); setEditing(null); };

  async function run(action) {
    setBusy(true); setProblem(null);
    try { await action(); reload(); return true; }
    catch (e) { setProblem(e.message); return false; }
    finally { setBusy(false); }
  }

  async function save(e) {
    e.preventDefault();
    const body = Object.fromEntries(Object.keys(EMPTY).map((k) => [k, form[k] ?? EMPTY[k]]));
    body.price = Number(body.price);
    const ok = await run(() => request(editing ? `${path}/${editing}` : path, { method: editing ? "PUT" : "POST", body }));
    if (ok) reset();
  }

  function remove(item) {
    if (!window.confirm(`Delete ${item.name}?`)) return;
    run(async () => {
      await request(`${path}/${item.id}`, { method: "DELETE" });
      if (editing === item.id) reset();
    });
  }

  return (
    <>
      <h1>Menu</h1>
      <form className="filters" onSubmit={save}>
        <label>Name<input required maxLength={100} value={form.name} onChange={set("name")} /></label>
        <label>Price (₹)<input required type="number" min="0.01" max="10000" step="0.01" value={form.price} onChange={set("price")} /></label>
        <label>Description<input maxLength={500} value={form.description} onChange={set("description")} /></label>
        <label>Dietary<input value={form.dietary} onChange={set("dietary")} /></label>
        <label>Image URL<input value={form.image} onChange={set("image")} /></label>
        <label>Available<input type="checkbox" checked={form.available} onChange={(e) => setForm({ ...form, available: e.target.checked })} /></label>
        <button className="btn btn-primary" disabled={busy}>{editing ? "Save changes" : "Add item"}</button>
        {editing && <button type="button" className="btn btn-ghost" onClick={reset}>Cancel</button>}
      </form>

      {(problem || error) && <div className="alert" role="alert">{problem || error.message}</div>}
      {loading && !data && <p className="muted">Loading menu…</p>}
      {data && !data.items.length && <p className="muted">No items yet. Add your first one above.</p>}

      <ul>
        {(data?.items ?? []).map((item) => (
          <li key={item.id}>
            <strong>{item.name}</strong> · ₹{item.price} {item.available === false && "(unavailable)"}{" "}
            <button className="btn btn-ghost" disabled={busy} onClick={() => { setEditing(item.id); setForm({ ...EMPTY, ...item }); }}>Edit</button>
            <button className="btn btn-ghost" disabled={busy} onClick={() => remove(item)}>Delete</button>
          </li>
        ))}
      </ul>
    </>
  );
}
