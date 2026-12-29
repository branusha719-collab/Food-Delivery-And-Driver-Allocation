import React, { useId } from 'react';
import { motion } from 'motion/react';
import { DIETS, dietOf } from '../lib/diet';
import './Diet.css';

/** The square with a dot that Indian menus and packets use. */
export const DietMark = ({ item, id = dietOf(item) }) => {
  const diet = DIETS.find((d) => d.id === id);
  return diet ? <span className={`diet-mark diet-${id}`} role="img" aria-label={diet.name} title={diet.name} /> : null;
};

export const DietFilter = ({ value, onChange }) => {
  const slider = useId();
  return (
    <div className="diet-filter" role="group" aria-label="Vegetarian or not">
      {[{ id: '', label: 'All' }, ...DIETS].map(({ id, label }) => (
        <button key={id} type="button" aria-pressed={value === id} onClick={() => onChange(id)}>
          {value === id && <motion.span className="diet-slider" layoutId={slider} transition={{ type: 'spring', stiffness: 480, damping: 32 }} />}
          {id && <span className={`diet-mark diet-${id}`} />}{label}
        </button>
      ))}
    </div>
  );
};
