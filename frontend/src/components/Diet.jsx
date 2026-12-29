import React from 'react';
import { DIETS, dietOf } from '../lib/diet';
import './Diet.css';

/** The square with a dot that Indian menus and packets use. */
export const DietMark = ({ item, id = dietOf(item) }) => {
  const diet = DIETS.find((d) => d.id === id);
  return diet ? <span className={`diet-mark diet-${id}`} role="img" aria-label={diet.name} title={diet.name} /> : null;
};

export const DietFilter = ({ value, onChange }) => (
  <div className="diet-filter" role="group" aria-label="Vegetarian or not">
    {[{ id: '', label: 'All' }, ...DIETS].map(({ id, label }) => (
      <button key={id} type="button" aria-pressed={value === id} onClick={() => onChange(id)}>
        {id && <span className={`diet-mark diet-${id}`} />}{label}
      </button>
    ))}
  </div>
);
