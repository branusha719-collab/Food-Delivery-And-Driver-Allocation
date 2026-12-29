import { normalizeOrder } from '../lib/order';

// The project has two backends with nearly the same API. The differences are
// handled in this file and in live.js, so screens don't need to know about them.
const IS_FASTAPI = import.meta.env.VITE_BACKEND === 'fastapi';

export const API_ORIGIN = (import.meta.env.VITE_API_URL || '').replace(/\/api\/?$/, '');

export const features = {
  /** Customers can cancel before the kitchen starts. */
  cancelOrder: IS_FASTAPI,
  /** Delivered orders can be rated. */
  reviews: IS_FASTAPI,
  /** Drivers accept or decline an assignment before collecting it. */
  acceptDelivery: IS_FASTAPI,
  /** Questions answered from the person's own orders and the menus. */
  assistant: IS_FASTAPI,
  /** Orders with a delivery area get an estimated arrival, and drivers share where they are. */
  areas: IS_FASTAPI,
};

export const DELIVERY_FEE = Number(import.meta.env.VITE_DELIVERY_FEE ?? (IS_FASTAPI ? 3.5 : 40));

export const isFastApi = IS_FASTAPI;

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

export async function request(path, { method = 'GET', body } = {}) {
  const token = localStorage.getItem('token');
  let response;
  try {
    response = await fetch(API_ORIGIN + path, {
      method,
      headers: {
        ...(body && { 'Content-Type': 'application/json' }),
        ...(token && { Authorization: `Bearer ${token}` }),
      },
      body: body && JSON.stringify(body),
    });
  } catch {
    throw new ApiError("Can't reach the server. Check your connection and try again.", 0);
  }

  const result = await response.json().catch(() => null);
  if (!result) {
    throw new ApiError("The server isn't responding. Try again in a moment.", 0);
  }
  if (!response.ok || !result.success) {
    // An expired session: let the app sign the person out.
    if (response.status === 401 && token && !path.startsWith('/api/auth/')) {
      window.dispatchEvent(new Event('foodgy-session-expired'));
      throw new ApiError('Your session has ended. Sign in again to continue.', 401);
    }
    throw new ApiError(result.message || 'Something went wrong. Try again.', response.status);
  }
  return result.data;
}

/* ---------- Sign in ---------- */

export const login = (email, password) =>
  request('/api/auth/login', { method: 'POST', body: { email, password } });

export async function register(name, email, password) {
  const session = await request('/api/auth/register', {
    method: 'POST',
    body: { name, email, password },
  });
  // FastAPI creates the account without signing in.
  return session.token ? session : login(email, password);
}

/* ---------- Restaurants ---------- */

const COVER_PHOTOS = [
  'photo-1517248135467-4c7edcad34c4',
  'photo-1555396273-367ea4eb4db5',
  'photo-1552566626-52f8b828add9',
  'photo-1414235077428-338989a2e8c0',
  'photo-1559339352-11d035aa65de',
].map((id) => `https://images.unsplash.com/${id}?w=1200&q=80`);

/** Always the same photo for the same restaurant. */
const coverFor = (id) =>
  COVER_PHOTOS[[...String(id)].reduce((sum, ch) => sum + ch.charCodeAt(0), 0) % COVER_PHOTOS.length];

const toMenuItem = (item, price) => ({
  id: String(item._id || item.id),
  name: item.name,
  description: item.description || '',
  category: item.category || '',
  price,
  image: item.imageUrl || item.image || '',
  dietary: item.dietary || '',
  available: item.available !== false,
});

/** A restaurant from FastAPI, with its menu included. */
const fromFastApi = (raw) => ({
  id: String(raw.id),
  name: raw.name,
  description: (raw.categories || '').split(' • ').filter((c) => !/^\$+$/.test(c)).join(', '),
  cuisine: (raw.categories || '').split(' • ')[0],
  address: raw.address || '',
  image: raw.image || coverFor(raw.id),
  rating: Number(raw.rating) || null,
  deliveryTime: raw.deliveryTime || '',
  distance: raw.distance || '',
  // Every order has a delivery fee, so "Free Delivery" from the sample data isn't shown.
  offer: raw.badge === 'Free Delivery' ? '' : raw.badge || '',
  menu: (raw.menu || []).map((item) => toMenuItem(item, item.price)),
});

const fromNode = (raw) => ({
  id: raw._id,
  name: raw.name,
  description: raw.description || '',
  cuisine: '',
  address: raw.address || '',
  image: coverFor(raw._id),
  rating: null,
  deliveryTime: '',
  distance: '',
  offer: '',
  menu: [],
});

export async function getRestaurants() {
  if (IS_FASTAPI) return (await request('/restaurants/')).map(fromFastApi);
  const { items } = await request('/api/restaurants?limit=100&active=true');
  return items.map(fromNode);
}

export async function getRestaurant(id) {
  if (IS_FASTAPI) return fromFastApi(await request(`/restaurants/${id}`));
  const [list, { items }] = await Promise.all([
    getRestaurants(),
    request(`/api/restaurants/${id}/menu?limit=100&sortBy=category&sortOrder=asc`),
  ]);
  const restaurant = list.find((r) => r.id === id);
  if (!restaurant) throw new ApiError('This restaurant is closed right now.', 404);
  return { ...restaurant, menu: items.map((item) => toMenuItem(item, item.price / 100)) };
}

/** Orders carry the database id, while FastAPI menus are looked up by number. */
export async function getRestaurantOfOrder(order) {
  if (!IS_FASTAPI) return getRestaurant(order.restaurant.id);
  const { items } = await request('/api/restaurants');
  const match = items.find((r) => r._id === order.restaurant.id);
  if (!match) throw new ApiError('This restaurant is no longer listed.', 404);
  return getRestaurant(match.id);
}

/* ---------- Orders ---------- */

export const getOrder = async (id) => normalizeOrder(await request(`/api/orders/${id}`));

export async function getMyOrders() {
  const { items } = await request('/api/orders?limit=100');
  return items.map(normalizeOrder);
}

export async function placeOrder({ restaurantId, address, area, items }) {
  return normalizeOrder(await request('/api/orders', {
    method: 'POST',
    body: {
      restaurantId,
      deliveryAddress: address,
      ...(features.areas && area && { deliveryArea: area }),
      items: items.map((item) => ({ menuItemId: item.id, quantity: item.quantity })),
    },
  }));
}

/** { etaMinutes, lowMinutes, highMinutes } if ordered now, or null when it can't be estimated. */
export const getEstimate = ({ restaurantId, area, items }) =>
  request('/api/orders/estimate', {
    method: 'POST',
    body: {
      restaurantId,
      deliveryArea: area,
      items: items.map((item) => ({ menuItemId: item.id, quantity: item.quantity })),
    },
  });

export const cancelOrder = (id) =>
  request(`/api/orders/${id}/cancel`, { method: 'PATCH', body: { reason: 'Cancelled by customer' } });

export const rateOrder = (orderId, rating) =>
  request('/api/records/reviews', { method: 'POST', body: { orderId, rating } });

/* ---------- Assistant ---------- */

/** `context` may hold an orderId or a restaurantId. */
export const askAssistant = (question, context = {}) =>
  request('/api/genai/assistant', { method: 'POST', body: { question, ...context } });
