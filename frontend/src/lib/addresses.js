import { useSyncExternalStore } from 'react';
import { areaName } from './areas';

// Saved delivery addresses, shared by the header, checkout and address book.
// They stay in this browser, in a separate list for each account. Signed out, there are none.
const LIST_KEY = 'foodgy_addresses';
const PICKED_KEY = 'foodgy_address_picked';
const listeners = new Set();

const parse = (key) => {
  try {
    return JSON.parse(localStorage.getItem(key));
  } catch {
    return null; // unreadable data counts as empty
  }
};
const owner = () => (localStorage.getItem('token') && parse('user')?.id) || null;

const read = () => {
  const who = owner();
  const addresses = (who && parse(`${LIST_KEY}:${who}`)) || [];
  const pickedId = localStorage.getItem(`${PICKED_KEY}:${who}`);
  const selected =
    addresses.find((a) => String(a.id) === pickedId) ||
    addresses.find((a) => a.isDefault) ||
    addresses[0] ||
    null;
  return { addresses, selected };
};

// Before, everyone on this browser shared one list. It goes to whoever is signed in now;
// with nobody signed in we can't tell whose it is, so it is removed.
const OLD_KEYS = [['demo_addresses', LIST_KEY], ['delivery_address_id', PICKED_KEY]];
OLD_KEYS.forEach(([old, key]) => {
  const value = localStorage.getItem(old);
  const mine = `${key}:${owner()}`;
  if (value && owner() && !localStorage.getItem(mine)) localStorage.setItem(mine, value);
  localStorage.removeItem(old);
});

let state = read();
/** Call after signing in or out, so the addresses always belong to the current account. */
export const refreshAddresses = () => {
  state = read();
  listeners.forEach((listener) => listener());
};
// Another tab signed in or out, or changed an address.
window.addEventListener('storage', refreshAddresses);

const subscribe = (listener) => {
  listeners.add(listener);
  return () => listeners.delete(listener);
};

export const useAddresses = () => useSyncExternalStore(subscribe, () => state);

export const saveAddresses = (addresses) => {
  if (!owner()) return;
  localStorage.setItem(`${LIST_KEY}:${owner()}`, JSON.stringify(addresses));
  refreshAddresses();
};

export const pickAddress = (id) => {
  if (!owner()) return;
  localStorage.setItem(`${PICKED_KEY}:${owner()}`, String(id));
  refreshAddresses();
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
