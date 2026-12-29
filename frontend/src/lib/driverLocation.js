import { useCallback, useEffect, useState } from 'react';
import { shareDriverLocation } from '../services/driverApi';
import { areaName } from './areas';
import { clock } from './order';

// The backend ignores locations older than 5 minutes.
const SHARE_EVERY_MS = 2 * 60 * 1000;
const SHARE_WHILE_DELIVERING_MS = 10 * 1000; // a customer is watching the map
const WAIT_MS = 10000;

const PROBLEMS = {
  1: 'Location is blocked in this browser. Choose the area you’re in to get nearby orders.',
};
const UNKNOWN = 'We couldn’t find your location. Choose the area you’re in to get nearby orders.';

/** The device's position. Asks for permission the first time. */
const devicePosition = () => new Promise((resolve, reject) => {
  if (!navigator.geolocation) { reject(new Error(UNKNOWN)); return; }
  // The browser's own timeout doesn't count the time a permission question stays open.
  setTimeout(() => reject(new Error(UNKNOWN)), WAIT_MS);
  navigator.geolocation.getCurrentPosition(
    ({ coords }) => resolve({ latitude: coords.latitude, longitude: coords.longitude }),
    (error) => reject(new Error(PROBLEMS[error.code] || UNKNOWN)),
    { timeout: WAIT_MS, maximumAge: 5000 },
  );
});

/** Shares the driver's position while they're online: from the device, or an area they chose. */
export function useDriverLocation(userId, online, { delivering = false, paused = false } = {}) {
  const key = `driver_area_${userId}`;
  const [area, setArea] = useState(() => localStorage.getItem(key) || '');
  const [status, setStatus] = useState(null); // { text, isError }

  /** Never throws: a driver without a location can still work. */
  const share = useCallback(async (chosen) => {
    setStatus((shown) => shown || { text: 'Getting your location…' });
    try {
      await shareDriverLocation(chosen ? { area: chosen } : await devicePosition());
      setStatus({
        text: `${chosen ? `Orders near ${areaName(chosen)} come to you first` : 'Using this device’s location'}. Updated at ${clock(new Date())}.`,
      });
    } catch (err) {
      const text = err.status === 422 ? `${err.message}. Choose the area you’re working in.` : err.message;
      setStatus({ text, isError: true });
    }
  }, []);

  const choose = (chosen) => {
    localStorage.setItem(key, chosen);
    setArea(chosen);
    setStatus(null);
  };

  useEffect(() => {
    if (!online) { setStatus(null); return undefined; }
    if (paused) return undefined;
    share(area);
    const timer = setInterval(() => share(area), delivering && !area ? SHARE_WHILE_DELIVERING_MS : SHARE_EVERY_MS);
    return () => clearInterval(timer);
  }, [online, area, share, delivering, paused]);

  return { area, status, choose, share: () => share(area) };
}
