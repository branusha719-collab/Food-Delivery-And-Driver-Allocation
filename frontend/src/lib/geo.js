/** Positions are [latitude, longitude]. */
const RAD = Math.PI / 180;

export const kmBetween = ([lat1, lon1], [lat2, lon2]) => {
  const a = Math.sin(((lat2 - lat1) * RAD) / 2) ** 2
    + Math.cos(lat1 * RAD) * Math.cos(lat2 * RAD) * Math.sin(((lon2 - lon1) * RAD) / 2) ** 2;
  return 12742 * Math.asin(Math.sqrt(a));
};

export const pathKm = (path) => path.slice(1).reduce((sum, point, i) => sum + kmBetween(path[i], point), 0);

/** The point a share (0 to 1) of the way along a path. */
export function pointAt(path, share) {
  let left = pathKm(path) * Math.min(Math.max(share, 0), 1);
  for (let i = 1; i < path.length; i += 1) {
    const step = kmBetween(path[i - 1], path[i]);
    if (step >= left && step > 0) {
      return path[i - 1].map((value, axis) => value + (path[i][axis] - value) * (left / step));
    }
    left -= step;
  }
  return path[path.length - 1];
}

/** Which part of the path is behind the position, and which is still ahead. */
export function splitAt(path, position) {
  let nearest = 0;
  path.forEach((point, i) => { if (kmBetween(point, position) < kmBetween(path[nearest], position)) nearest = i; });
  return { behind: [...path.slice(0, nearest), position], ahead: [position, ...path.slice(nearest + 1)] };
}

/** Google's encoded polyline format, which routes.json uses. */
export function decodePath(text) {
  const path = [];
  let index = 0;
  let lat = 0;
  let lon = 0;
  const next = () => {
    let result = 0;
    let shift = 0;
    let byte;
    do {
      byte = text.charCodeAt(index++) - 63;
      result |= (byte & 31) << shift;
      shift += 5;
    } while (byte >= 32);
    return result & 1 ? ~(result >> 1) : result >> 1;
  };
  while (index < text.length) {
    lat += next();
    lon += next();
    path.push([lat / 1e5, lon / 1e5]);
  }
  return path;
}

let saved; // the file is the same for every order
const loadRoutes = () => {
  saved ||= fetch('/routes.json').then((r) => (r.ok ? r.json() : {})).catch(() => { saved = null; return {}; });
  return saved;
};

/** Roads from a restaurant to a delivery area, or a straight line when we have no road for it. */
export async function roadTo(order) {
  const { restaurant, destination } = order;
  if (!restaurant.position || !destination) return null;
  const road = (await loadRoutes())[`${restaurant.number}-${destination.area}`];
  return [restaurant.position, ...(road ? decodePath(road) : []), destination.position];
}
