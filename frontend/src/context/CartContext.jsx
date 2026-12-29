import React, { createContext, useContext, useEffect, useState } from 'react';
import { flyToCart } from '../lib/flyToCart';
import { useDialog } from '../lib/useDialog';

const CartContext = createContext();
const KEY = 'foodgy_cart';
const EMPTY = { restaurant: null, items: [] };
const MAX_QUANTITY = 50; // the server's limit for one dish

export const useCart = () => useContext(CartContext);

const readCart = () => {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY));
    return saved?.items?.length ? saved : EMPTY;
  } catch {
    return EMPTY;
  }
};

const ReplaceCart = ({ from, to, onKeep, onReplace }) => {
  const ref = useDialog(onKeep);
  return (
    <div className="modal-overlay" onClick={onKeep}>
      <div ref={ref} className="modal-box" role="dialog" aria-modal="true" aria-labelledby="replace-title"
        onClick={(e) => e.stopPropagation()}>
        <h3 id="replace-title">Start a new cart?</h3>
        <p className="modal-text">
          Your cart has items from {from}. Adding this clears them and starts an order from {to}.
        </p>
        <div className="modal-actions">
          <button className="btn-quiet" onClick={onKeep}>Keep my cart</button>
          <button className="btn-primary" onClick={onReplace}>Start new cart</button>
        </div>
      </div>
    </div>
  );
};

/** One cart, from one restaurant at a time. It survives a page refresh. */
export const CartProvider = ({ children }) => {
  const [cart, setCart] = useState(readCart);
  const [pending, setPending] = useState(null); // a cart waiting for "replace?"

  useEffect(() => { localStorage.setItem(KEY, JSON.stringify(cart)); }, [cart]);

  // Keep a second tab in step, so it can't overwrite this cart with an old one.
  useEffect(() => {
    const update = (event) => { if (event.key === KEY) setCart(readCart()); };
    window.addEventListener('storage', update);
    return () => window.removeEventListener('storage', update);
  }, []);

  const setQuantity = (item, quantity) =>
    setCart((current) => {
      const items = current.items
        .map((i) => (i.id === item.id ? { ...i, quantity: Math.min(quantity, MAX_QUANTITY) } : i))
        .filter((i) => i.quantity > 0);
      return items.length ? { ...current, items } : EMPTY;
    });

  /** `button` is where the dish starts its jump into the cart. */
  const add = (restaurant, item, button) => {
    const from = { id: restaurant.id, name: restaurant.name };
    const line = { id: item.id, name: item.name, price: item.price, image: item.image, dietary: item.dietary, quantity: 1 };
    if (cart.restaurant && cart.restaurant.id !== from.id) {
      setPending({ restaurant: from, items: [line] });
      return;
    }
    flyToCart(button);
    const existing = cart.items.find((i) => i.id === item.id);
    if (existing) setQuantity(item, existing.quantity + 1);
    else setCart((current) => ({ restaurant: from, items: [...current.items, line] }));
  };

  const value = {
    restaurant: cart.restaurant,
    items: cart.items,
    count: cart.items.reduce((sum, i) => sum + i.quantity, 0),
    subtotal: cart.items.reduce((sum, i) => sum + i.price * i.quantity, 0),
    quantityOf: (id) => cart.items.find((i) => i.id === id)?.quantity || 0,
    add,
    setQuantity,
    replace: (restaurant, items) =>
      setCart({ restaurant: { id: restaurant.id, name: restaurant.name }, items }),
    clear: () => setCart(EMPTY),
  };

  return (
    <CartContext.Provider value={value}>
      {children}
      {pending && (
        <ReplaceCart from={cart.restaurant?.name} to={pending.restaurant.name}
          onKeep={() => setPending(null)} onReplace={() => { setCart(pending); setPending(null); }} />
      )}
    </CartContext.Provider>
  );
};
