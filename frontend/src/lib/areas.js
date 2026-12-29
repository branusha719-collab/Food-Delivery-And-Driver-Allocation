// The delivery areas the backend knows (BANGALORE_ZONES in app/ml/data/geo.py).
export const AREAS = [
  { id: 'BLR_BLD', name: 'Bellandur' },
  { id: 'BLR_HSR', name: 'HSR Layout' },
  { id: 'BLR_IND', name: 'Indiranagar' },
  { id: 'BLR_JAY', name: 'Jayanagar' },
  { id: 'BLR_KOR', name: 'Koramangala' },
  { id: 'BLR_MAL', name: 'Malleswaram' },
  { id: 'BLR_CBD', name: 'MG Road / CBD' },
  { id: 'BLR_WHT', name: 'Whitefield' },
];

/** Chosen when none of the areas fits. Such orders are delivered, but get no estimated arrival. */
export const OTHER_AREA = 'OTHER';

export const areaName = (id) => AREAS.find((a) => a.id === id)?.name || '';

/** The area to send with an order, or undefined. */
export const areaForOrder = (address) => (areaName(address?.area) ? address.area : undefined);
