// All money from the backend is integer paise (1 rupee = 100 paise).
export const money = (paise) => {
  const value = (Number(paise) || 0) / 100;
  return new Intl.NumberFormat("en-IN", {
    style: "currency", currency: "INR", trailingZeroDisplay: "stripIfInteger",
    minimumFractionDigits: Number.isInteger(value) ? 0 : 2, maximumFractionDigits: 2,
  }).format(value);
};
export const dateTime = (iso) =>
  iso ? new Date(iso).toLocaleString("en-IN", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }) : "—";
/** The same moment as a spreadsheet understands it: 2026-12-29 14:36:00, in India. */
export const csvTime = (iso) => (iso ? new Date(iso).toLocaleString("sv-SE", { timeZone: "Asia/Kolkata" }) : "");
export const minutesSince = (iso) => Math.max(0, Math.floor((Date.now() - new Date(iso).getTime()) / 60000));

/** 12 -> "12 min", 125 -> "2 h", 3000 -> "2 days" */
export const duration = (min) => {
  if (min < 60) return `${min} min`;
  if (min < 1440) return `${Math.floor(min / 60)} h`;
  const days = Math.floor(min / 1440);
  return `${days} day${days === 1 ? "" : "s"}`;
};

// "restaurantActiveOrders" -> "Restaurant active orders"
export const readable = (k) => {
  const s = k.replace(/_/g, " ").replace(/([a-z])([A-Z])/g, "$1 $2").toLowerCase()
    .replace(/\beta\b/, "ETA").replace(/( at)? utc$/, "");
  return s.charAt(0).toUpperCase() + s.slice(1);
};

// Local calendar day boundaries as ISO timestamps, so "to" includes the whole local day.
export const startOfDayIso = (yyyyMmDd) => (yyyyMmDd ? new Date(`${yyyyMmDd}T00:00:00`).toISOString() : undefined);
export const endOfDayIso = (yyyyMmDd) => (yyyyMmDd ? new Date(`${yyyyMmDd}T23:59:59.999`).toISOString() : undefined);

export function toCsv(rows, columns) {
  const esc = (v) => {
    let s = String(v ?? "");
    if (/^[=+\-@\t\r]/.test(s)) s = `'${s}`; // avoid spreadsheet formula injection
    return `"${s.replace(/"/g, '""')}"`;
  };
  const head = columns.map((c) => esc(c.csvLabel ?? c.label)).join(",");
  const body = rows.map((r) => columns.map((c) => esc(c.csv ? c.csv(r) : r[c.key])).join(","));
  return [head, ...body].join("\n");
}
/** `content` is CSV text, or a file from the server. The first character tells Excel the text is UTF-8. */
export function download(filename, content) {
  const url = URL.createObjectURL(content instanceof Blob ? content : new Blob(["\ufeff", content], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url; a.download = filename; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
