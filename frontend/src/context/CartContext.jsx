import React, { createContext, useContext, useEffect, useState } from 'react';

const CartContext = createContext();
const KEY = 'foodgy_cart';
const EMPTY = { restaurant: null, items: [] };

export const useCart = () => useContext(CartContext);

const readCart = () => {
  try {
    return JSON.parse(localStorage.getItem(KEY)) || EMPTY;
  } catch {
    return EMPTY;
  }
};

/** One cart, from one restaurant at a time. It survives a page refresh. */
export const CartProvider = ({ children }) => {
  const [cart, setCart] = useState(readCart);
  const [pending, setPending] = useState(null); // a cart waiting for "replace?"

  useEffect(() => { localStorage.setItem(KEY, JSON.stringify(cart)); }, [cart]);

  const setQuantity = (item, quantity) =>
    setCart((current) => {
      const items = current.items
        .map((i) => (i.id === item.id ? { ...i, quantity } : i))
        .filter((i) => i.quantity > 0);
      return items.length ? { ...current, items } : EMPTY;
    });

  const add = (restaurant, item) => {
    const from = { id: restaurant.id, name: restaurant.name };
    const line = { id: item.id, name: item.name, price: item.price, quantity: 1 };
    if (cart.restaurant && cart.restaurant.id !== from.id) {
      setPending({ restaurant: from, items: [line] });
      return;
    }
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
        <div className="modal-overlay" onClick={() => setPending(null)}>
          <div className="modal-box" role="dialog" aria-modal="true" aria-labelledby="replace-title"
            onClick={(e) => e.stopPropagation()}>
            <h3 id="replace-title">Start a new cart?</h3>
            <p className="modal-text">
              Your cart has items from {cart.restaurant?.name}. Adding this clears them and starts
              an order from {pending.restaurant.name}.
            </p>
            <div className="modal-actions">
              <button className="btn-quiet" onClick={() => setPending(null)}>Keep my cart</button>
              <button className="btn-primary" autoFocus onClick={() => { setCart(pending); setPending(null); }}>
                Start new cart
              </button>
            </div>
          </div>
        </div>
      )}
    </CartContext.Provider>
  );
};
