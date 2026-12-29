import React, { useEffect, useRef } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { CookingPot, HouseLine, Moped } from '@phosphor-icons/react';
import { splitAt } from '../lib/geo';
import './LiveMap.css';

const MOVE_MS = 2800; // a little under the time between two positions

const pin = (icons, kind) => L.divIcon({
  className: `map-pin map-pin-${kind}`,
  html: icons.current.querySelector(`[data-pin=${kind}]`).innerHTML,
  iconSize: [46, 46],
  iconAnchor: [23, 23],
});

/** The restaurant, the delivery area, the roads between them and the driver, who glides between positions. */
const LiveMap = ({ order, road }) => {
  const box = useRef(null);
  const icons = useRef(null); // Leaflet wants its markers as HTML text
  const drawn = useRef(null);
  const { restaurant, destination, driverAt, status } = order;
  const at = driverAt?.position;
  const key = [restaurant.position, destination?.position].join('|');

  useEffect(() => {
    const map = L.map(box.current, { scrollWheelZoom: false, zoomControl: false, attributionControl: true });
    map.attributionControl.setPrefix(false);
    L.control.zoom({ position: 'bottomleft' }).addTo(map);
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 18,
      attribution: '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap</a>',
    }).addTo(map);
    L.marker(restaurant.position, { icon: pin(icons, 'kitchen'), keyboard: false }).addTo(map);
    if (destination) L.marker(destination.position, { icon: pin(icons, 'home'), keyboard: false }).addTo(map);
    const line = (options) => L.polyline([], { lineCap: 'round', lineJoin: 'round', interactive: false, ...options }).addTo(map);
    drawn.current = {
      map,
      edge: line({ color: '#fff', weight: 11 }),
      done: line({ color: '#b98aa6', weight: 6 }),
      left: line({ color: '#d4420c', weight: 6 }),
      driver: null,
    };
    map.setView(restaurant.position, 14);
    const resize = new ResizeObserver(() => map.invalidateSize());
    resize.observe(box.current);
    return () => { resize.disconnect(); map.remove(); drawn.current = null; };
  }, [key]);

  // Show everything that matters now: once the food is with the driver, that includes the driver.
  useEffect(() => {
    const { map } = drawn.current;
    const points = [...(road || [restaurant.position]), ...(at ? [at] : [])];
    if (points.length > 1) map.fitBounds(L.latLngBounds(points), { paddingTopLeft: [50, 100], paddingBottomRight: [50, 40], maxZoom: 16, animate: false });
  }, [road, status, Boolean(at)]);

  useEffect(() => {
    const { map, edge, done, left } = drawn.current;
    const path = road || [];
    const show = (position) => {
      const riding = status === 'PICKED_UP' && position && path.length > 1;
      const parts = riding ? splitAt(path, position) : { behind: [], ahead: path };
      edge.setLatLngs(path);
      done.setLatLngs(status === 'DELIVERED' ? path : parts.behind);
      left.setLatLngs(status === 'DELIVERED' ? [] : parts.ahead);
    };

    if (!at) {
      drawn.current.driver?.remove();
      drawn.current.driver = null;
      show(null);
      return undefined;
    }
    if (!drawn.current.driver) {
      drawn.current.driver = L.marker(at, { icon: pin(icons, 'driver'), zIndexOffset: 1000, keyboard: false }).addTo(map);
      show(at);
      return undefined;
    }
    const { driver } = drawn.current;
    const from = driver.getLatLng();
    const start = performance.now();
    let frame;
    const move = (time) => {
      const share = Math.min(1, (time - start) / MOVE_MS);
      const position = [from.lat + (at[0] - from.lat) * share, from.lng + (at[1] - from.lng) * share];
      driver.setLatLng(position);
      show(position);
      if (share < 1) frame = requestAnimationFrame(move);
    };
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      driver.setLatLng(at);
      show(at);
    } else {
      frame = requestAnimationFrame(move);
    }
    return () => cancelAnimationFrame(frame);
  }, [road, status, at?.join()]);

  return (
    <>
      <div ref={icons} hidden>
        <span data-pin="kitchen"><CookingPot size={24} weight="fill" /></span>
        <span data-pin="home"><HouseLine size={24} weight="fill" /></span>
        <span data-pin="driver"><Moped size={26} weight="fill" /></span>
      </div>
      <div ref={box} className="live-map" role="group"
        aria-label={`Map from ${restaurant.name} to your area${at ? ', with your driver' : ''}`} />
    </>
  );
};

export default LiveMap;
