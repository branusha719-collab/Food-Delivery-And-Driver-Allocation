import { useCallback, useEffect, useRef, useState } from 'react';
import { shareDriverLocation } from '../services/driverApi';
import { pointAt, roadTo } from './geo';

const RIDE_MS = 75000;
const STEP_MS = 3000;

/**
 * Moves the driver along the road without anyone riding, so the customer's map can be shown
 * at a desk. The positions are saved as "simulated" and the customer's page says so.
 * At the end it keeps the last position until the order moves on.
 */
export function usePracticeRide(onError) {
  const [riding, setRiding] = useState(null); // the order and status it is riding for
  const timer = useRef(null);

  const stop = useCallback(() => {
    clearInterval(timer.current);
    setRiding(null);
  }, []);
  useEffect(() => () => clearInterval(timer.current), []);

  const start = async (order) => {
    clearInterval(timer.current);
    const road = await roadTo(order);
    if (!road) { onError(new Error('This order has no delivery area, so there is no road to follow.')); return; }
    // Before pickup the driver comes from the customer's side, towards the restaurant.
    const path = order.status === 'PICKED_UP' ? road : [...road].reverse();
    const from = order.status === 'PICKED_UP' ? 0 : 0.55;
    const began = Date.now();
    const step = async () => {
      const share = Math.min(1, (Date.now() - began) / RIDE_MS);
      const [latitude, longitude] = pointAt(path, from + (1 - from) * share);
      try {
        await shareDriverLocation({ latitude, longitude, simulated: true });
      } catch (err) {
        stop();
        onError(err);
      }
    };
    setRiding(`${order.id}-${order.status}`);
    timer.current = setInterval(step, STEP_MS);
    step();
  };
  return { riding, start, stop };
}
