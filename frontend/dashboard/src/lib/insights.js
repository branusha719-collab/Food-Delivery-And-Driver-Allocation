import { STATUS_LABEL } from "./status.js";
import { money } from "./format.js";

const DAY = 86400000;
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

/** Today's date in India, which is the calendar the backend groups by. */
export const todayIst = (now = Date.now()) => new Date(now + 5.5 * 3600000).toISOString().slice(0, 10);

/** One row per day up to today, so a day without orders shows as a gap and not as a missing date. */
export function fillDays(byDay = [], days, today = todayIst()) {
  const known = new Map(byDay.map((d) => [d.date, d]));
  const last = Date.parse(`${today}T00:00:00Z`);
  return Array.from({ length: days }, (_, i) => {
    const date = new Date(last - (days - 1 - i) * DAY).toISOString().slice(0, 10);
    return known.get(date) ?? { date, orders: 0, revenuePaise: 0 };
  });
}

export const dayLabel = (date) =>
  new Date(`${date}T00:00:00Z`).toLocaleDateString("en-IN", { day: "numeric", month: "short", timeZone: "UTC" });

/** 0 -> "12 am", 20 -> "8 pm" */
export const hourLabel = (hour) => `${hour % 12 || 12} ${hour < 12 ? "am" : "pm"}`;

/** The highest row, or null when every row is zero. */
export const peak = (rows, key) => rows.reduce((best, row) => (row[key] > (best?.[key] ?? 0) ? row : best), null);

/** Shown with every model result: the models learned from generated data. */
export const MODEL_NOTICE = "The model learned from generated Bengaluru data. Use its results as a demonstration, not as live figures.";

/** The lowest average of one figure over [name, metrics] rows. Used where less is better. */
export const bestValue = (rows, key) => Math.min(...rows.map(([, m]) => m[key]?.mean ?? Infinity));

/** Says plainly who wrote a text: a language model, or the server's own template. */
export function sourceLabel(providerUsed) {
  const name = String(providerUsed || "");
  if (!name) return "Not recorded";
  if (/fallback|template/i.test(name)) return "Built-in template, no AI model was used";
  if (/gemini/i.test(name)) return "Google Gemini";
  return name.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
}

/** 0.2888 -> "29%" */
export const percent = (share) => `${Math.round(share * 100)}%`;

/** 5.4 -> "5.4 min later", -3 -> "3 min earlier", against the predicted time. */
export const difference = (minutes) => {
  const size = Math.abs(minutes).toFixed(1).replace(/\.0$/, "");
  return size === "0" ? "On time" : `${size} min ${minutes > 0 ? "later" : "earlier"}`;
};

export const MAX_UPLOAD_BYTES = 4 * 1024 * 1024;
export const fileSize = (bytes) =>
  bytes < 1024 ? plural(bytes, "byte") : bytes < 1048576 ? `${Math.round(bytes / 1024)} KB` : `${(bytes / 1048576).toFixed(1)} MB`;

/** What is wrong with a chosen file, or an empty string. The server checks again. */
export function fileProblem(file) {
  if (!/\.(csv|xlsx)$/i.test(file.name)) return `${file.name} isn't a CSV or Excel (.xlsx) file.`;
  if (!file.size) return `${file.name} is empty.`;
  if (file.size > MAX_UPLOAD_BYTES) return `${file.name} is ${fileSize(file.size)}. The limit is 4 MB, so split it into smaller files.`;
  return "";
}

const label = (status) => STATUS_LABEL[status].toLowerCase();
const STATUSES = new RegExp(`\\b(${Object.keys(STATUS_LABEL).join("|")})\\b`, "g");

/** Assistant replies can carry raw order ids and status codes. Write them the way the screens do. */
export const tidyAnswer = (text) => String(text || "")
  .replace(/\{((?:\s*'[A-Z_]+':\s*\d+,?)+)\s*\}/g, (_, counts) =>
    [...counts.matchAll(/'([A-Z_]+)':\s*(\d+)/g)].map(([, s, n]) => `${n} ${label(s)}`).join(", "))
  .replace(STATUSES, label)
  .replace(/\b[a-f\d]{24}\b/gi, (id) => `#${id.slice(-6).toUpperCase()}`)
  .replace(/\b(\d+) (available menu item|menu item|item|order|review)\(s\)/g, (_, n, noun) => plural(Number(n), noun))
  .replace(/Your authorized account scope shows (\d+ orders?) with status counts ([^.]*)\./, (_, total, counts) =>
    `Your account shows ${total}${counts ? `: ${counts}` : ""}.`)
  .trim();

/** The briefing's built-in template writes figures the way the database does. */
export const tidyBriefing = (text) => tidyAnswer(String(text || "")
  .replace(/READY for dispatch/g, "ready for dispatch")
  .replace(/(\d+) READY order\(s\) have/, "Orders waiting for pickup: $1, with")
  .replace(/₹(\d+(?:\.\d+)?)/g, (_, rupees) => money(Number(rupees) * 100))
  .replace(/peak IST hours \[([\d, ]+)\]/, (_, hours) => `busiest at ${hours.split(",").map((h) => hourLabel(Number(h))).join(", ")}`));

export const AUDIT_ACTIONS = [
  "LOGIN_SUCCESS", "LOGIN_FAILED", "ORDER_STATUS_CHANGED", "ORDER_CANCELLED", "DRIVER_ASSIGNED", "DISPATCH_QUESTIONED", "DISPATCH_ANSWERED",
  "USER_UPDATED", "USER_BLOCKED", "USER_UNBLOCKED", "USER_DELETED",
  "MENU_ITEM_CREATED", "MENU_ITEM_UPDATED", "MENU_ITEM_DELETED", "DATA_UPLOADED", "REPORT_CREATED",
];
/** "USER_BLOCKED" -> "User blocked" */
export const actionLabel = (action) => String(action || "").replace(/[_.]/g, " ").toLowerCase().replace(/^./, (c) => c.toUpperCase());

// Audit log: { id, at, actorName, actorRole, action, target, detail }
const text = (v) => (v == null || v === "" ? "" : typeof v === "object"
  ? Object.entries(v).map(([k, x]) => `${k}: ${text(x)}`).join(", ") : String(v));
const FIELD_NAMES = { isActive: "account status", restaurantId: "restaurant", vehicleType: "vehicle" };
/** "Changed: isActive" and "menu_items: 3 rows accepted" as people write them. */
const plainDetail = (s) => (s.startsWith("Changed: ")
  ? s.replace(/\w+/g, (word) => FIELD_NAMES[word] ?? word)
  : s.replace(/^menu_items:/, "Menu items:").replace(/^orders_history:/, "Past orders:"));
export const toAuditRow = (raw) => ({
  id: String(raw.id),
  at: raw.at,
  who: raw.actorName || "System",
  role: raw.actorRole || "",
  action: actionLabel(raw.action),
  target: tidyAnswer(text(raw.target)),
  detail: plainDetail(tidyAnswer(text(raw.detail))),
});

/** The last three questions and answers, so the assistant understands follow-up questions. */
export const recentTurns = (messages) => messages.flatMap((message, index) => {
  const question = messages[index - 1];
  return message.from === 'reply' && question?.from === 'user'
    ? [{ question: question.text, answer: message.text.slice(0, 2000) }] : [];
}).slice(-3);
