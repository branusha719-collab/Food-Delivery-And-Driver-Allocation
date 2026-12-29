import { useSyncExternalStore } from 'react';

const KEY = 'foodgy_favorites';
const listeners = new Set();

const read = () => {
  try {
    return JSON.parse(localStorage.getItem(KEY)) || [];
  } catch {
    return [];
  }
};
let favorites = read();

const subscribe = (listener) => {
  listeners.add(listener);
  return () => listeners.delete(listener);
};

export const useFavorites = () => useSyncExternalStore(subscribe, () => favorites);

export const toggleFavorite = ({ id, name, image, description }) => {
  favorites = favorites.some((f) => f.id === id)
    ? favorites.filter((f) => f.id !== id)
    : [...favorites, { id, name, image, description }];
  localStorage.setItem(KEY, JSON.stringify(favorites));
  listeners.forEach((listener) => listener());
};
