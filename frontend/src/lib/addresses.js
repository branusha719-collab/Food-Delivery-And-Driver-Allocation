import { useSyncExternalStore } from 'react';
import { areaName } from './areas';

// Saved delivery addresses, shared by the header, checkout and address book.
const LIST_KEY = 'demo_addresses';
const PICKED_KEY = 'delivery_address_id';
const listeners = new Set();

const read = () => {
  let addresses = [];
  try {
    addresses = JSON.parse(localStorage.getItem(LIST_KEY)) || [];
  } catch {
    // Unreadable data: start with an empty list.
  }
  const pickedId = localStorage.getItem(PICKED_KEY);
  const selected =
    addresses.find((a) => String(a.id) === pickedId) ||
    addresses.find((a) => a.isDefault) ||
    addresses[0] ||
    null;
  return { addresses, selected };
};

let state = read();
const refresh = () => {
  state = read();
  listeners.forEach((listener) => listener());
};

const subscribe = (listener) => {
  listeners.add(listener);
  return () => listeners.delete(listener);
};

export const useAddresses = () => useSyncExternalStore(subscribe, () => state);

export const saveAddresses = (addresses) => {
  localStorage.setItem(LIST_KEY, JSON.stringify(addresses));
  refresh();
};

export const pickAddress = (id) => {
  localStorage.setItem(PICKED_KEY, String(id));
  refresh();
};

export const addAddress = (fields) => {
  const address = { type: 'home', label: 'Home', ...fields, id: Date.now() };
  saveAddresses([...state.addresses, { ...address, isDefault: state.addresses.length === 0 }]);
  pickAddress(address.id);
};

export const setAddressArea = (id, area) =>
  saveAddresses(state.addresses.map((a) => (a.id === id ? { ...a, area } : a)));

export const addressLine = (a) => {
  const area = areaName(a.area);
  const known = area && a.address.toLowerCase().includes(area.toLowerCase());
  return [a.address, !known && area, a.city, a.zip].filter(Boolean).join(', ');
};
