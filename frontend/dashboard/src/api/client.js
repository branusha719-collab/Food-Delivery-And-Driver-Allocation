import axios from "axios";
import { API_URL } from "../config.js";
import { readable } from "../lib/format.js";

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

/** The first field the server refused, in words: "Item count: input should be less than or equal to 100." */
export function invalidField(problems) {
  const p = Array.isArray(problems) ? problems[0] : null;
  if (!p?.msg) return "";
  const field = p.loc?.at(-1);
  const text = p.msg.replace(/^Value error, /, "").replace(/[a-z]+[A-Z]\w*/g, (word) => readable(word).toLowerCase());
  return typeof field === "string" && field !== "body" ? `${readable(field)}: ${text.toLowerCase()}.` : `${text.charAt(0).toUpperCase()}${text.slice(1)}.`;
}

async function send(path, { method = "GET", body, params, onProgress, responseType } = {}) {
  // Axios drops undefined and null params; empty strings are removed here.
  const query = Object.fromEntries(Object.entries(params || {}).filter(([, v]) => v !== ""));
  let res;
  try {
    res = await axios({
      url: API_URL + path,
      method,
      params: query,
      data: body, // a FormData body gets its multipart header from the browser
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      responseType,
      onUploadProgress: onProgress && ((e) => onProgress(e.total ? e.loaded / e.total : 0)),
      validateStatus: () => true, // HTTP errors are handled below
    });
  } catch {
    throw new ApiError("Can't reach the server. Check your connection and that the backend is running.", "NETWORK_ERROR", 0);
  }
  let json = res.data && typeof res.data === "object" ? res.data : null;
  // A failed download still answers with JSON, wrapped in the blob we asked for.
  if (json instanceof Blob) json = res.status >= 400 ? await json.text().then(JSON.parse).catch(() => null) : null;
  if (res.status === 401 && token && onUnauthorized) onUnauthorized();
  if (res.status >= 400 || json?.success === false) {
    // The web server in front of the API answers an oversized request itself, without JSON.
    const fallback = res.status === 413 ? "This file is too large. The limit is 4 MB." : `The server returned an error (${res.status}).`;
    const invalid = json?.errorCode === "VALIDATION_ERROR" && invalidField(json.data);
    throw new ApiError(invalid || json?.message || fallback, json?.errorCode || "UNKNOWN", res.status);
  }
  // A page instead of data, for example from a proxy, would break the screen that asked for it.
  if (!json && !responseType) throw new ApiError("The server sent an answer this page can't read.", "BAD_RESPONSE", res.status);
  return { json, data: res.data };
}

export async function request(path, options) {
  const { json, data } = await send(path, options);
  return json && "data" in json ? json.data : data;
}

/** A file that needs the sign-in token, so it can't be a plain link. */
export const requestFile = async (path) => (await send(path, { responseType: "blob" })).data;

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
