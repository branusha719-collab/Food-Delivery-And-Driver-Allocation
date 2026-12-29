import { useEffect, useState } from 'react';

export const DIETS = [
  { id: 'veg', label: 'Veg', name: 'Vegetarian' },
  { id: 'egg', label: 'Egg', name: 'Contains egg' },
  { id: 'nonveg', label: 'Non-veg', name: 'Not vegetarian' },
];

/** 'veg', 'egg', 'nonveg', or '' for a dish whose restaurant hasn't said. */
export const dietOf = (item) => {
  const text = (item.dietary || '').toLowerCase().replace(/[^a-z]/g, '');
  if (text === 'vegan' || text === 'vegetarian') return 'veg';
  return DIETS.some((d) => d.id === text) ? text : '';
};

export const isPureVeg = (menu) => menu.length > 0 && menu.every((item) => dietOf(item) === 'veg');

const KEY = 'foodgy_diet';
const CHANGED = 'foodgy-diet';

/** The person's choice, kept for every menu and the next visit. '' shows everything. */
export function useDiet() {
  const [diet, setDiet] = useState(() => localStorage.getItem(KEY) || '');
  useEffect(() => {
    const update = () => setDiet(localStorage.getItem(KEY) || '');
    window.addEventListener(CHANGED, update);
    return () => window.removeEventListener(CHANGED, update);
  }, []);
  const choose = (id) => {
    localStorage.setItem(KEY, id);
    window.dispatchEvent(new Event(CHANGED));
  };
  return [diet, choose];
}
