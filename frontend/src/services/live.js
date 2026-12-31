import { io } from 'socket.io-client';
import { API_ORIGIN, isFastApi } from './api';
import { getToken } from '../lib/session';

const POLL_MS = 15000;

/**
 * Calls `onChange` whenever an order may have changed, so the screen can reload it.
 * Node pushes over Socket.IO and FastAPI over a plain WebSocket. If neither can
 * connect, a slow poll keeps the screen correct.
 *
 * @returns {() => void} stop listening
 */
export function watchOrders({ orderId, driverId, onChange, onConnection }) {
  let queued;
  const changed = () => {
    clearTimeout(queued); // one update can arrive as several events
    queued = setTimeout(onChange, 150);
  };

  const stopSocket = (isFastApi ? openWebSocket : openSocketIo)({
    orderId, driverId, changed, onConnection,
  });
  const poll = setInterval(onChange, POLL_MS);

  return () => {
    clearTimeout(queued);
    clearInterval(poll);
    stopSocket();
  };
}

function openSocketIo({ orderId, driverId, changed, onConnection }) {
  const socket = io(API_ORIGIN || undefined);
  const relevant = (order) => {
    if (orderId ? order._id === orderId : true) changed();
  };

  socket.on('connect', () => {
    if (orderId) socket.emit('join_order', orderId);
    if (driverId) socket.emit('join_driver', driverId);
    onConnection?.(true);
    changed(); // catch up on anything missed while disconnected
  });
  socket.on('disconnect', () => onConnection?.(false));
  socket.on('connect_error', () => onConnection?.(false));
  socket.on('order_updated', relevant);
  socket.on('driver_assigned', relevant);
  socket.on('new_assignment', relevant);

  return () => {
    socket.off();
    socket.disconnect();
  };
}

function openWebSocket({ orderId, changed, onConnection }) {
  let socket;
  let retry;
  let attempts = 0;
  let stopped = false;

  const connect = () => {
    const url = new URL('/ws/updates', API_ORIGIN || window.location.href);
    url.protocol = url.protocol.replace('http', 'ws');
    url.searchParams.set('token', getToken() || '');
    socket = new WebSocket(url);

    socket.onmessage = (event) => {
      const message = JSON.parse(event.data);
      if (message.event === 'connected') {
        attempts = 0;
        onConnection?.(true);
        changed();
      } else if (orderId ? message.orderId === orderId : message.event !== 'driver_moved') {
        changed();
      }
    };
    socket.onclose = () => {
      if (stopped) return;
      onConnection?.(false);
      retry = setTimeout(connect, Math.min(1000 * 2 ** attempts++, 30000));
    };
  };
  // Waiting a tick avoids opening a socket that React's strict mode closes at once.
  retry = setTimeout(connect, 0);

  return () => {
    stopped = true;
    clearTimeout(retry);
    socket?.close();
  };
}
