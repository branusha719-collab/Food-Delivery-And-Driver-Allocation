import { useRef, useState } from "react";
import { Sparkle } from "@phosphor-icons/react";
import Shell from "../components/Shell.jsx";
import PageHead from "../components/PageHead.jsx";
import { Skeleton } from "../components/Charts.jsx";
import RestaurantPicker from "./RestaurantPicker.jsx";
import { RESTAURANT_NAV } from "./nav.js";
import { useRestaurant } from "./useRestaurant.js";
import { useAsync } from "../lib/useAsync.js";
import { request } from "../api/client.js";
import { writeContent } from "../api/insights.js";
import { sourceLabel } from "../lib/insights.js";
import { money } from "../lib/format.js";

const EMPTY = { name: "", price: "", description: "", dietary: "", image: "", available: true };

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
  const [writing, setWriting] = useState(false);
  const [draft, setDraft] = useState(null); // { source, before } after the description was written for us
  const formRef = useRef(null);
  const nameRef = useRef(null);
  const formId = useRef(0); // a draft for one dish must not land in another

  const set = (key) => (e) => { const { value } = e.target; setForm((f) => ({ ...f, [key]: value })); };
  const show = (item, id) => { formId.current += 1; setForm(item); setEditing(id); setDraft(null); setWriting(false); setProblem(null); };
  const reset = () => show(EMPTY, null);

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

  function edit(item) {
    show({ ...EMPTY, ...item }, item.id);
    formRef.current.scrollIntoView({ block: "center" });
    nameRef.current.focus({ preventScroll: true });
  }

  async function write() {
    const current = formId.current;
    const before = form.description;
    setWriting(true); setProblem(null);
    try {
      const { text, providerUsed } = await writeContent({
        kind: "menu_description", name: form.name.trim(), dietary: form.dietary.trim() || undefined, notes: before.trim().slice(0, 300) || undefined,
      });
      if (current !== formId.current) return;
      setForm((f) => ({ ...f, description: text.slice(0, 500) }));
      setDraft({ source: sourceLabel(providerUsed), before });
    } catch (e) {
      if (current === formId.current) setProblem(`The description wasn't written. ${e.message}`);
    } finally {
      if (current === formId.current) setWriting(false);
    }
  }

  const items = data?.items ?? [];
  return (
    <>
      <PageHead title="Menu" text="What customers can order from you." />
      <form ref={formRef} className="panel menu-form" onSubmit={save}>
        <h2>{editing ? `Edit ${items.find((i) => i.id === editing)?.name ?? "dish"}` : "Add a dish"}</h2>
        <label className="m-name">Name<input ref={nameRef} required maxLength={100} value={form.name} onChange={set("name")} /></label>
        <label className="m-price">Price (₹)<input required type="number" min="0.01" max="10000" step="0.01" value={form.price} onChange={set("price")} /></label>
        <label className="m-diet">Dietary<input list="dietary" value={form.dietary} onChange={set("dietary")} /></label>
        <datalist id="dietary"><option value="Veg" /><option value="Non-Veg" /><option value="Vegan" /></datalist>
        <div className="m-desc">
          <div className="field-head">
            <label htmlFor="description">Description</label>
            <button type="button" className="btn btn-small" onClick={write} disabled={writing || busy || !form.name.trim()}>
              <Sparkle size={16} weight="fill" aria-hidden="true" />{writing ? "Writing…" : "Write description"}
            </button>
          </div>
          <textarea id="description" rows={3} maxLength={500} value={form.description} onChange={set("description")}
            className={writing ? "being-written" : ""} readOnly={writing} aria-describedby="draft-note" />
          <p id="draft-note" className="hint" aria-live="polite">
            {draft ? (
              <>Draft, not saved yet. Check it and change anything you like. Written by: {draft.source}.{" "}
                <button type="button" className="text-btn" onClick={() => { setForm((f) => ({ ...f, description: draft.before })); setDraft(null); }}>Undo</button></>
            ) : form.name.trim() ? "Anything you type here first is used as notes for the draft." : "Enter a name first to have a description written for you."}
          </p>
        </div>
        <label className="m-image">Image URL<input type="text" inputMode="url" value={form.image} onChange={set("image")} /></label>
        <label className="m-available"><input type="checkbox" checked={form.available} onChange={(e) => setForm({ ...form, available: e.target.checked })} />Available to order</label>
        <div className="m-actions">
          <button className="btn btn-primary" disabled={busy || writing}>{editing ? "Save changes" : "Add item"}</button>
          {editing && <button type="button" className="btn btn-ghost" onClick={reset}>Cancel</button>}
        </div>
      </form>

      {(problem || error) && <div className="alert" role="alert">{problem || error.message}{!problem && <button className="btn" onClick={reload}>Try again</button>}</div>}
      {loading && !data && <div role="status" aria-label="Loading menu" className="dishes">{[0, 1, 2, 3].map((i) => <Skeleton key={i} height={84} />)}</div>}
      {data && !items.length && <p className="empty-board">No dishes yet. Add your first one above.</p>}

      <ul className="dishes">
        {items.map((item) => (
          <li key={item.id} className={item.available === false ? "dish off" : "dish"}>
            <Thumb src={item.image} name={item.name} />
            <div className="dish-text">
              <strong>{item.name}</strong>
              <p>{item.description}</p>
              <span>
                {item.dietary && <span className="pill">{item.dietary}</span>}
                {item.available === false && <span className="pill pill-bad">Unavailable</span>}
              </span>
            </div>
            <span className="dish-price">{money(item.price * 100)}</span>
            <div className="dish-actions">
              <button className="btn btn-ghost" aria-label={`Edit ${item.name}`} disabled={busy} onClick={() => edit(item)}>Edit</button>
              <button className="btn btn-ghost" aria-label={`Delete ${item.name}`} disabled={busy} onClick={() => remove(item)}>Delete</button>
            </div>
          </li>
        ))}
      </ul>
    </>
  );
}

function Thumb({ src, name }) {
  const [failed, setFailed] = useState("");
  return src && failed !== src
    ? <img className="thumb" src={src} alt="" loading="lazy" onError={() => setFailed(src)} />
    : <span className="thumb" aria-hidden="true">{name?.[0]?.toUpperCase()}</span>;
}
