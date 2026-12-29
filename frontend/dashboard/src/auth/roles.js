// Backend roles are lowercase: customer, driver, admin, restaurant.
export const normalizeUser = (u) => (u ? { ...u, role: String(u.role || "").toLowerCase(), restaurantId: u.restaurantId || null } : null);

// Where each role lands after signing in. Drivers and customers are told there to use the Foodgy app.
export const homeFor = (user) => (user?.role === "admin" ? "/admin" : "/restaurant");

/** The customer and driver app: same address without "admin.", or one port lower on a computer. */
export const appUrl = ({ protocol, hostname, port }) =>
  (port ? `${protocol}//${hostname}:${port - 1}` : `${protocol}//${hostname.replace(/^admin\./, "")}`);
