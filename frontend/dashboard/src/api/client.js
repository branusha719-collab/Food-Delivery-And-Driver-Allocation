import axios from "axios";
import { API_URL } from "../config.js";

// Every call goes through here so the backend envelope
// { success, message, errorCode, data } is handled in exactly one place.
let token = null;
export const setToken = (t) => { token = t; };
export const getToken = () => token;

// Called when the server rejects our token (expired or invalid) so the app can sign the user out.
let onUnauthorized = null;
export const setUnauthorizedHandler = (fn) => { onUnauthorized = fn; };

export class ApiError extends Error {
  constructor(message, errorCode, status) {
    super(message);
    this.errorCode = errorCode;
    this.status = status;
  }
}

export async function request(path, { method = "GET", body, params } = {}) {
  // Axios drops undefined and null params; empty strings are removed here.
  const query = Object.fromEntries(Object.entries(params || {}).filter(([, v]) => v !== ""));
  let res;
  try {
    res = await axios({
      url: API_URL + path,
      method,
      params: query,
      data: body,
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      validateStatus: () => true, // HTTP errors are handled below
    });
  } catch {
    throw new ApiError("Can't reach the server. Check your connection and that the backend is running.", "NETWORK_ERROR", 0);
  }
  const json = res.data && typeof res.data === "object" ? res.data : null;
  if (res.status === 401 && token && onUnauthorized) onUnauthorized();
  if (res.status >= 400 || json?.success === false) {
    throw new ApiError(json?.message || `The server returned an error (${res.status}).`, json?.errorCode || "UNKNOWN", res.status);
  }
  return json && "data" in json ? json.data : res.data;
}

// Backend list shape: { items, pagination: { page, limit, totalItems, totalPages } }
export function toPage(raw, page = 1, pageSize = 10, mapItem = (x) => x) {
  const items = (Array.isArray(raw) ? raw : raw?.items ?? []).map(mapItem);
  const total = raw?.pagination?.totalItems ?? raw?.total ?? items.length;
  return { items, total, page, pageSize };
}
export const emptyPage = (page = 1, pageSize = 10) => ({ items: [], total: 0, page, pageSize });

// UI table state -> backend query parameters
export const listParams = ({ page, pageSize, sort, dir }) => ({
  page, limit: pageSize, sortBy: sort || undefined, sortOrder: sort ? dir : undefined,
});
