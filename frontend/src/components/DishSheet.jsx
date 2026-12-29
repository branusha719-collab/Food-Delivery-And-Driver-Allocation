import React from 'react';
import { X } from '@phosphor-icons/react';
import { useDialog } from '../lib/useDialog';
import { DIETS, dietOf } from '../lib/diet';
import { money } from '../lib/order';
import { DietMark } from './Diet';
import Photo from './Photo';
import './DishSheet.css';

/** One dish up close. `children` is the button that adds it. */
const DishSheet = ({ dish, restaurant, onClose, children }) => {
  const ref = useDialog(onClose);
  const diet = DIETS.find((d) => d.id === dietOf(dish));
  return (
    <div className="modal-overlay" onClick={onClose}>
      <div ref={ref} className="dish-sheet" role="dialog" aria-modal="true" aria-labelledby="dish-title" onClick={(e) => e.stopPropagation()}>
        <Photo src={dish.image.replace(/\/preview$/, '')} fallback={dish.image} name={dish.name} className="dish-sheet-photo" />
        <button className="dish-sheet-close" aria-label="Close" onClick={onClose}><X size={20} weight="bold" /></button>
        <div className="dish-sheet-body">
          {diet && <p className="dish-sheet-diet"><DietMark item={dish} /> {diet.name}</p>}
          <h2 id="dish-title">{dish.name}</h2>
          <p>{dish.description}</p>
          <p className="dish-sheet-from">From {restaurant.name}{restaurant.deliveryTime && `, usually ${restaurant.deliveryTime}`}</p>
          <div className="item-foot"><span className="item-price">{money(dish.price)}</span>{children}</div>
        </div>
      </div>
    </div>
  );
};

export default DishSheet;
