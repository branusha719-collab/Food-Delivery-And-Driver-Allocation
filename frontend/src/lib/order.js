// Everything the screens need to know about an order's lifecycle, in one place.

export const STEPS = [
  { status: 'PLACED', label: 'Order placed' },
  { status: 'RESTAURANT_ACCEPTED', label: 'Restaurant accepted' },
  { status: 'PREPARING', label: 'Being cooked' },
  { status: 'READY', label: 'Ready for pickup' },
  { status: 'DRIVER_ASSIGNED', label: 'Driver assigned' },
  { status: 'PICKED_UP', label: 'Out for delivery' },
  { status: 'DELIVERED', label: 'Delivered' },
];

const LABELS = {
  ...Object.fromEntries(STEPS.map((s) => [s.status, s.label])),
  REJECTED: 'Declined by restaurant',
  CANCELLED: 'Cancelled',
};

export const statusLabel = (status) => LABELS[status] || status;
export const stepIndex = (status) => STEPS.findIndex((s) => s.status === status);
export const isStopped = (status) => status === 'REJECTED' || status === 'CANCELLED';
export const isFinished = (status) => status === 'DELIVERED' || isStopped(status);

/** Short code shown to both the customer and the driver, so they can match it. */
export const orderCode = (id) => String(id).slice(-6).toUpperCase();

const rupees = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', trailingZeroDisplay: 'stripIfInteger' });
export const money = (amount) => rupees.format(amount || 0);

export const clock = (date) =>
  date.toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit' });

export const dayAndTime = (date) =>
  `${date.toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })}, ${clock(date)}`;

export const isToday = (date) => date.toDateString() === new Date().toDateString();

const placeOf = ({ latitude, longitude }) => (latitude == null || longitude == null ? null : [latitude, longitude]);

/**
 * Turns an order from either backend into the shape the screens use.
 * Money arrives in paise and leaves in rupees.
 */
export function normalizeOrder(raw) {
  const restaurant = raw.restaurantId && typeof raw.restaurantId === 'object'
    ? raw.restaurantId
    : { _id: raw.restaurantId };
  const placedAt = new Date(raw.createdAt);
  const updatedAt = new Date(raw.updatedAt || raw.createdAt);

  // FastAPI records when each status happened. Node only stores the first and
  // latest change, so the steps in between have no time to show.
  const times = {};
  for (const entry of raw.statusHistory || []) times[entry.status] = new Date(entry.at);
  times.PLACED ||= placedAt;
  if (raw.status !== 'PLACED') times[raw.status] ||= updatedAt;

  const after = (minutes) => new Date(placedAt.getTime() + minutes * 60000);

  return {
    id: raw._id,
    code: orderCode(raw._id),
    status: raw.status,
    restaurant: {
      id: restaurant._id,
      name: restaurant.name || 'Restaurant',
      address: restaurant.address || '',
      /** The number that menus and pages use, unlike the database id above. */
      number: restaurant.id ?? restaurant._id,
      cuisine: (restaurant.categories || '').split(' • ')[0],
      image: restaurant.image || '',
      position: placeOf(restaurant),
    },
    items: (raw.items || []).map((item) => ({
      id: String(item.menuItemId),
      name: item.itemNameSnapshot,
      quantity: item.quantity,
      image: item.image || '',
      dietary: item.dietary || '',
      price: item.subtotal / 100 / item.quantity,
      total: item.subtotal / 100,
    })),
    subtotal: raw.subtotal / 100,
    deliveryFee: raw.deliveryFee / 100,
    total: raw.totalAmount / 100,
    address: raw.deliveryAddress,
    /** The centre of the area the customer chose. The app doesn't know the exact address. */
    destination: raw.deliveryZone && raw.deliveryLatitude != null
      ? { area: raw.deliveryZone, position: [raw.deliveryLatitude, raw.deliveryLongitude] } : null,
    /** Only sent while a driver is working on the order. source: 'gps', 'area' or 'simulated'. */
    driverAt: raw.driverLocation
      ? { position: placeOf(raw.driverLocation), source: raw.driverLocation.locationSource } : null,
    rating: raw.rating || 0,
    placedAt,
    updatedAt,
    times,
    /** When it should arrive, or null for orders without a prediction. */
    arrival: raw.prediction
      ? { from: after(raw.prediction.lowMinutes), to: after(raw.prediction.highMinutes) }
      : null,
    driver: raw.driver || null,
    accepted: raw.driverAssignmentStatus === 'ACCEPTED',
    reason: raw.cancellationReason || '',
  };
}
