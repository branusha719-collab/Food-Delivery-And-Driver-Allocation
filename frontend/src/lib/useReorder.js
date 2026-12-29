import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useCart } from '../context/CartContext';
import { getRestaurantOfOrder } from '../services/api';

/** Rebuilds the cart from today's menu, so prices and availability are current. */
export function useReorder() {
  const cart = useCart();
  const navigate = useNavigate();
  const [busyId, setBusyId] = useState(null);
  const [error, setError] = useState('');

  const reorder = async (order) => {
    setBusyId(order.id);
    setError('');
    try {
      const restaurant = await getRestaurantOfOrder(order);
      const lines = order.items.flatMap(({ id, quantity }) => {
        const dish = restaurant.menu.find((item) => item.id === id && item.available);
        return dish ? [{ id, name: dish.name, price: dish.price, image: dish.image, dietary: dish.dietary, quantity }] : [];
      });
      if (lines.length < order.items.length) {
        throw new Error(`Some of these dishes aren't available at ${restaurant.name} right now. Open the menu to choose others.`);
      }
      cart.replace(restaurant, lines);
      navigate('/order/checkout');
    } catch (err) {
      setError(err.message);
      setBusyId(null);
    }
  };
  return { reorder, busyId, error };
}
