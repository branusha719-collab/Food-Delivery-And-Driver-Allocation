import { describe, expect, test } from "vitest";
import { money, toCsv, startOfDayIso, endOfDayIso } from "../src/lib/format.js";
import { RESTAURANT_ACTIONS, STATUS } from "../src/lib/status.js";
import { normalizeOrder } from "../src/api/orders.js";
import { scoreParts } from "../src/lib/fairness.js";
import { toPage, emptyPage, listParams } from "../src/api/client.js";

describe("money (paise -> rupees)", () => {
  test("formats whole and fractional rupees", () => {
    expect(money(80300)).toContain("803");
    expect(money(80350)).toContain("803.50");
    expect(money(undefined)).toContain("0");
  });
});

describe("restaurant transitions", () => {
  test("only offers the transitions the restaurant role owns", () => {
    expect(RESTAURANT_ACTIONS[STATUS.PLACED].map((a) => a.to)).toEqual([STATUS.ACCEPTED, STATUS.REJECTED]);
    expect(RESTAURANT_ACTIONS[STATUS.ACCEPTED].map((a) => a.to)).toEqual([STATUS.PREPARING]);
    expect(RESTAURANT_ACTIONS[STATUS.PREPARING].map((a) => a.to)).toEqual([STATUS.READY]);
    expect(RESTAURANT_ACTIONS[STATUS.READY]).toBeUndefined();
    expect(RESTAURANT_ACTIONS[STATUS.DELIVERED]).toBeUndefined();
  });
  test("rejecting requires confirmation", () => {
    expect(RESTAURANT_ACTIONS[STATUS.PLACED].find((a) => a.to === STATUS.REJECTED).confirm).toBe(true);
  });
});

describe("normalizeOrder (backend shape)", () => {
  const raw = {
    _id: "6aaf9c26cc9f185a78036c99", customerId: "customer-101", driverId: null, status: "PLACED",
    restaurantId: { _id: "r1", name: "Spice" }, deliveryAddress: "Flat 301", subtotal: 76300, deliveryFee: 4000, totalAmount: 80300,
    items: [{ menuItemId: "m1", itemNameSnapshot: "Biryani", unitPrice: 34900, quantity: 2, subtotal: 69800 }],
    createdAt: "2026-09-20T08:41:10.748Z",
  };
  test("maps ids, items and populated restaurant", () => {
    const o = normalizeOrder(raw);
    expect(o.id).toBe("6aaf9c26cc9f185a78036c99");
    expect(o.ref).toBe("036C99");
    expect(o.items[0]).toMatchObject({ name: "Biryani", quantity: 2 });
    expect(o.restaurantName).toBe("Spice");
    expect(o.totalAmount).toBe(80300);
  });
  test("handles an unpopulated restaurant id and missing items", () => {
    const o = normalizeOrder({ ...raw, restaurantId: "abc", items: undefined });
    expect(o.restaurantId).toBe("abc");
    expect(o.items).toEqual([]);
  });
});

describe("pagination helpers", () => {
  test("reads the backend pagination envelope", () => {
    const p = toPage({ items: [{ a: 1 }], pagination: { totalItems: 42 } }, 2, 10);
    expect(p).toEqual({ items: [{ a: 1 }], total: 42, page: 2, pageSize: 10 });
  });
  test("empty page and query mapping", () => {
    expect(emptyPage()).toEqual({ items: [], total: 0, page: 1, pageSize: 10 });
    expect(listParams({ page: 2, pageSize: 25, sort: "createdAt", dir: "asc" })).toEqual({ page: 2, limit: 25, sortBy: "createdAt", sortOrder: "asc" });
    expect(listParams({ page: 1, pageSize: 10, sort: "", dir: "asc" }).sortBy).toBeUndefined();
  });
});

describe("csv + dates", () => {
  test("escapes quotes and neutralises spreadsheet formulas", () => {
    const csv = toCsv([{ n: 'a "b"', f: "=SUM(A1)" }], [{ key: "n", label: "N" }, { key: "f", label: "F" }]);
    expect(csv).toContain('"a ""b"""');
    expect(csv).toContain("\"'=SUM(A1)\"");
  });
  test("day boundaries are ordered and empty-safe", () => {
    expect(new Date(startOfDayIso("2026-09-20")) < new Date(endOfDayIso("2026-09-20"))).toBe(true);
    expect(startOfDayIso("")).toBeUndefined();
  });
});

import { normalizeUser, homeFor } from "../src/auth/roles.js";
describe("auth roles (backend uses lowercase)", () => {
  test("normalizes the user and routes by role", () => {
    const u = normalizeUser({ id: "1", name: "K", role: "Restaurant", restaurantId: "r1" });
    expect(u.role).toBe("restaurant");
    expect(homeFor(u)).toBe("/restaurant");
    expect(homeFor({ role: "admin" })).toBe("/admin");
    expect(normalizeUser(null)).toBeNull();
    expect(normalizeUser({ role: "admin" }).restaurantId).toBeNull();
  });
});

import { recentTurns, actionLabel, dayLabel, fileProblem, fillDays, hourLabel, peak, sourceLabel, tidyAnswer, toAuditRow, todayIst } from "../src/lib/insights.js";
describe("analytics", () => {
  test("fills days without orders, ending today in India", () => {
    const rows = fillDays([{ date: "2026-12-28", orders: 4, revenuePaise: 90000 }], 3, "2026-12-29");
    expect(rows.map((r) => [r.date, r.orders])).toEqual([["2026-12-27", 0], ["2026-12-28", 4], ["2026-12-29", 0]]);
    expect(todayIst(Date.parse("2026-12-28T20:00:00Z"))).toBe("2026-12-29");
    expect(dayLabel("2026-12-28")).toContain("28");
  });
  test("names hours and finds the busiest one", () => {
    expect([0, 9, 12, 20].map(hourLabel)).toEqual(["12 am", "9 am", "12 pm", "8 pm"]);
    expect(peak([{ hour: 1, orders: 2 }, { hour: 2, orders: 5 }], "orders").hour).toBe(2);
    expect(peak([{ hour: 1, orders: 0 }], "orders")).toBeNull();
  });
});

describe("uploads", () => {
  test("accepts CSV and Excel up to 4 MB and explains the rest", () => {
    expect(fileProblem({ name: "menu.CSV", size: 900 })).toBe("");
    expect(fileProblem({ name: "menu.xlsx", size: 4 * 1024 * 1024 })).toBe("");
    expect(fileProblem({ name: "menu.pdf", size: 900 })).toContain("isn't a CSV");
    expect(fileProblem({ name: "menu.csv", size: 0 })).toContain("empty");
    expect(fileProblem({ name: "menu.csv", size: 5 * 1024 * 1024 })).toContain("5.0 MB");
  });
});

describe("generated text", () => {
  test("says whether a model or the template wrote it", () => {
    expect(sourceLabel("deterministic_fallback")).toContain("no AI model");
    expect(sourceLabel("gemini")).toBe("Google Gemini");
    expect(sourceLabel(undefined)).toBe("Not recorded");
  });
  test("tidies status codes, counts and order ids", () => {
    expect(tidyAnswer("Your authorized account scope shows 4 order(s) with status counts {'DELIVERED': 3, 'PLACED': 1}."))
      .toBe("Your account shows 4 orders: 3 delivered, 1 new.");
    expect(tidyAnswer("Order 6b3363dd00f0a106a69e3930 is PICKED_UP (1 item(s)).")).toBe("Order #9E3930 is picked up (1 item).");
  });
});

import { difference, percent } from "../src/lib/insights.js";
describe("model accuracy", () => {
  test("puts shares and differences in words", () => {
    expect(percent(0.2888)).toBe("29%");
    expect([5.4, -3, 0, 0.04].map(difference)).toEqual(["5.4 min later", "3 min earlier", "On time", "On time"]);
  });
});

describe("audit rows", () => {
  test("reads action codes as words", () => {
    expect(actionLabel("MENU_ITEM_UPDATED")).toBe("Menu item updated");
    expect(actionLabel(null)).toBe("");
  });
  test("maps the contract fields and survives missing ones", () => {
    expect(toAuditRow({ id: 1, at: "x", actorName: "Asha", actorRole: "admin", action: "USER_BLOCKED", target: "Ravi", detail: { isActive: false } }))
      .toEqual({ id: "1", at: "x", who: "Asha", role: "admin", action: "User blocked", target: "Ravi", detail: "isActive: false" });
    expect(toAuditRow({ id: 2 })).toMatchObject({ who: "System", action: "", target: "", detail: "" });
  });
});

import { ALL_STATUSES, STATUS_LABEL } from "../src/lib/status.js";
import { csvTime, duration, readable } from "../src/lib/format.js";
import { invalidField } from "../src/api/client.js";
import { appUrl } from "../src/auth/roles.js";
import { bestValue, tidyBriefing } from "../src/lib/insights.js";
describe("found while testing in a browser", () => {
  test("cancelled orders have a name, a stage and a filter", () => {
    expect(ALL_STATUSES).toContain("CANCELLED");
    ALL_STATUSES.forEach((s) => expect(STATUS_LABEL[s]).toBeTruthy());
  });
  test("drivers and customers get a working link to the app", () => {
    expect(homeFor({ role: "driver" })).toBe("/restaurant"); // shows the message with the link
    expect(appUrl({ protocol: "https:", hostname: "admin.1-2-3-4.sslip.io", port: "" })).toBe("https://1-2-3-4.sslip.io");
    expect(appUrl({ protocol: "http:", hostname: "localhost", port: "8081" })).toBe("http://localhost:8080");
  });
  test("says which field the server refused", () => {
    expect(invalidField([{ loc: ["body", "itemCount"], msg: "Input should be less than or equal to 100" }])).toBe("Item count: input should be less than or equal to 100.");
    expect(invalidField([{ loc: ["body"], msg: "Value error, uniqueItemCount cannot exceed itemCount" }])).toBe("Unique item count cannot exceed item count.");
    expect(invalidField(null)).toBe("");
  });
  test("exports India time, spreadsheet headings and no formulas", () => {
    expect(csvTime("2026-12-29T09:06:00Z")).toBe("2026-12-29 14:36:00");
    expect(toCsv([{ a: "\tx" }], [{ key: "a", label: "Amount", csvLabel: "Amount (₹)" }])).toBe('"Amount (₹)"\n"\'\tx"');
  });
  test("long waits and model codes are readable", () => {
    expect([4, 125, 1500, 3000].map(duration)).toEqual(["4 min", "2 h", "1 day", "2 days"]);
    expect(["trainedAtUtc", "eta_best", "HistGradientBoostingRegressor"].map(readable)).toEqual(["Trained", "ETA best", "Hist gradient boosting regressor"]);
  });
  test("audit details name the changed field", () => {
    expect(toAuditRow({ id: 1, detail: "Changed: isActive, name" }).detail).toBe("Changed: account status, name");
    expect(toAuditRow({ id: 1, detail: "menu_items: 3 rows accepted, 0 rejected" }).detail).toBe("Menu items: 3 rows accepted, 0 rejected");
  });
  test("the briefing reads like a sentence", () => {
    expect(tidyBriefing("Observed 440 total orders (₹573357.41 gross, 1 READY for dispatch).")).toBe("Observed 440 total orders (₹5,73,357.41 gross, 1 ready for dispatch).");
    expect(tidyBriefing("1 READY order(s) have 0 drivers; peak IST hours [20, 21].")).toBe("Orders waiting for pickup: 1, with 0 drivers; busiest at 8 pm, 9 pm.");
  });
  test("the best strategy is the lowest value, also for distance", () => {
    const rows = [["nearest", { total_travel_km: { mean: 2098 } }], ["ml_dispatch", { total_travel_km: { mean: 2668 } }]];
    expect(bestValue(rows, "total_travel_km")).toBe(2098);
  });
});

test("the assistant gets the last three finished questions and answers", () => {
  const chat = [1, 2, 3, 4].flatMap((n) => [{ from: "user", text: `q${n}` }, { from: "reply", text: `a${n}` }]);
  expect(recentTurns([...chat, { from: "user", text: "open" }])).toEqual([
    { question: "q2", answer: "a2" }, { question: "q3", answer: "a3" }, { question: "q4", answer: "a4" }]);
});

test("a driver's score shows its parts, and one bar when they were not saved", () => {
  const parts = { travel: 26, urgency: 4, workload: 0, position: 0.4, rating: -0.3 };
  expect(scoreParts({ score: 30.1, parts }).map((p) => p.name)).toEqual(["travel", "urgency", "position"]);
  expect(scoreParts({ score: 30.1 })).toEqual([{ name: "travel", value: 30.1 }]);
});
