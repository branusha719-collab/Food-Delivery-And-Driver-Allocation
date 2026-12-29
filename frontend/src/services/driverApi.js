import { isFastApi, request } from './api';
import { normalizeOrder } from '../lib/order';

/**
 * The id that orders are assigned to. On the Node backend that is the linked
 * driver profile (e.g. "DRV001"), not the id of the login account.
 */
export const driverIdOf = (user) => user.driverId || user.id;

export async function getAssignedOrders(user) {
  // FastAPI already limits a driver to their own orders.
  const filter = isFastApi ? '' : `&driverId=${encodeURIComponent(driverIdOf(user))}`;
  const { items } = await request(`/api/orders?limit=100${filter}`);
  return items.map(normalizeOrder);
}

export const updateOrderStatus = (orderId, status) =>
  request(`/api/orders/${orderId}/status`, { method: 'PATCH', body: { status } });

export const acceptDelivery = (orderId) =>
  request(`/api/drivers/orders/${orderId}/accept`, { method: 'POST' });

export const declineDelivery = (orderId) =>
  request(`/api/drivers/orders/${orderId}/reject`, { method: 'POST' });

export const getDriverProfile = () => request('/api/drivers/profile');

/** `place` is { latitude, longitude } or { area }. */
export const shareDriverLocation = (place) =>
  request('/api/drivers/location', { method: 'PATCH', body: place });

export const updateDriverAvailability = (isOnline) =>
  request('/api/drivers/availability', { method: 'PATCH', body: { isOnline } });

/** Why this driver did or didn't get their latest orders: { items, share }. */
export const getDecisions = () => request('/api/drivers/decisions?limit=10');

export const questionDecision = (decisionId, topic, note) =>
  request(`/api/drivers/decisions/${decisionId}/question`, { method: 'POST', body: { topic, note: note || null } });
