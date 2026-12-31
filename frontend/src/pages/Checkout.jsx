import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Clock, Minus, Plus, WarningCircle } from '@phosphor-icons/react';
import { useAuth } from '../context/AuthContext';
import { useCart } from '../context/CartContext';
import { DietMark } from '../components/Diet';
import Photo from '../components/Photo';
import AreaSelect from '../components/AreaSelect';
import { DELIVERY_FEE, features, getEstimate, placeOrder } from '../services/api';
import { addAddress, addressLine, pickAddress, setAddressArea, useAddresses } from '../lib/addresses';
import { areaForOrder } from '../lib/areas';
import { money } from '../lib/order';
import './Checkout.css';

const AddressForm = ({ onDone }) => {
  const [fields, setFields] = useState({ address: '', area: '', city: '', zip: '' });
  const bind = (name) => ({
    value: fields[name],
    onChange: (e) => setFields({ ...fields, [name]: e.target.value }),
  });

  return (
    <form className="address-form" onSubmit={(e) => { e.preventDefault(); addAddress(fields); onDone(); }}>
      <label className="field wide">
        Flat, building and street
        <input required minLength={5} maxLength={200} pattern=".*\S.*" title="Enter your address" autoComplete="street-address" {...bind('address')} />
      </label>
      {features.areas && (
        <label className="field wide">
          Area
          <AreaSelect required {...bind('area')} />
        </label>
      )}
      <label className="field">
        City
        <input required maxLength={60} pattern=".*\S.*" title="Enter your city" autoComplete="address-level2" {...bind('city')} />
      </label>
      <label className="field">
        PIN code
        <input required inputMode="numeric" autoComplete="postal-code" pattern="[0-9 ]{4,8}"
          title="Numbers only" {...bind('zip')} />
      </label>
      <button className="btn-quiet">Deliver to this address</button>
    </form>
  );
};

/** The estimated arrival for the current cart and area. Null while there is nothing to show. */
const useEstimate = ({ restaurantId, area, items, signedIn }) => {
  const [estimate, setEstimate] = useState(null);
  const cartKey = items.map((item) => `${item.id}:${item.quantity}`).join();

  useEffect(() => {
    setEstimate(null);
    if (!features.areas || !signedIn || !area || !cartKey) return undefined;
    let current = true;
    getEstimate({ restaurantId, area, items })
      .then((result) => current && setEstimate(result))
      .catch(() => {}); // ordering works without it
    return () => { current = false; };
    // cartKey stands for items, which is a new array on every render.
  }, [restaurantId, area, cartKey, signedIn]);
  return estimate;
};

const Checkout = () => {
  const navigate = useNavigate();
  const { user, openSignIn } = useAuth();
  const cart = useCart();
  const { addresses, selected } = useAddresses();
  const [adding, setAdding] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const area = areaForOrder(selected);
  const needsArea = features.areas && selected && !selected.area;
  const estimate = useEstimate({
    restaurantId: cart.restaurant?.id, area, items: cart.items, signedIn: user?.role === 'customer',
  });

  const handlePlaceOrder = async () => {
    setLoading(true);
    setError('');
    try {
      const order = await placeOrder({
        restaurantId: cart.restaurant.id,
        address: addressLine(selected),
        area,
        items: cart.items,
      });
      navigate(`/order/${order.id}`, { replace: true });
      cart.clear();
    } catch (err) {
      setError(err.message);
      setLoading(false);
    }
  };

  if (cart.items.length === 0) {
    return (
      <div className="checkout-page empty-cart">
        <h1>Your cart is empty</h1>
        <Link className="btn-primary" to="/">Find something to eat</Link>
      </div>
    );
  }

  const total = cart.subtotal + DELIVERY_FEE;
  const isCustomer = !user || user.role === 'customer';

  return (
    <div className="checkout-page">
      <div className="checkout-container">
        <div className="checkout-details">
          <h1>Checkout</h1>

          <section className="checkout-section card-level-1">
            <h2>Deliver to</h2>
            {addresses.map((address) => (
              <label key={address.id} className="address-option">
                <input type="radio" name="address" checked={selected?.id === address.id}
                  onChange={() => pickAddress(address.id)} />
                <span><strong>{address.label || 'Address'}</strong>{addressLine(address)}</span>
              </label>
            ))}
            {needsArea && (
              <label className="field area-question">
                Which area is {selected.label || 'this address'} in?
                <AreaSelect value="" onChange={(e) => setAddressArea(selected.id, e.target.value)} />
              </label>
            )}
            {!user ? <p>Sign in to choose or add your delivery address.</p> : adding || addresses.length === 0
              ? <AddressForm onDone={() => setAdding(false)} />
              : <button className="link-button" onClick={() => setAdding(true)}>Add another address</button>}
          </section>

          <section className="checkout-section card-level-1">
            <h2>Payment</h2>
            <p>Pay the driver when your food arrives.</p>
          </section>
        </div>

        <section className="checkout-summary card-level-1">
          <div className="summary-head">
            <h2>{cart.restaurant.name}</h2>
            <button className="link-button" onClick={cart.clear}>Empty cart</button>
          </div>
          <ul className="summary-items">
            {cart.items.map((item) => (
              <li key={item.id}>
                <Photo src={item.image} fallback={item.image?.replace(/\/preview$/, '')} className="summary-photo" />
                <span className="summary-name"><DietMark item={item} /> {item.name}</span>
                <span className="stepper">
                  <button aria-label={`Remove one ${item.name}`} onClick={() => cart.setQuantity(item, item.quantity - 1)}>
                    <Minus size={14} weight="bold" />
                  </button>
                  <span aria-live="polite"><span key={item.quantity} className="count-step">{item.quantity}</span></span>
                  <button aria-label={`Add one more ${item.name}`} onClick={() => cart.setQuantity(item, item.quantity + 1)}>
                    <Plus size={14} weight="bold" />
                  </button>
                </span>
                <span className="summary-price">{money(item.price * item.quantity)}</span>
              </li>
            ))}
          </ul>
          <div className="summary-calc">
            <div className="calc-row"><span>Items</span><span>{money(cart.subtotal)}</span></div>
            <div className="calc-row"><span>Delivery</span><span>{money(DELIVERY_FEE)}</span></div>
          </div>
          <div className="summary-total"><span>Total</span><span>{money(total)}</span></div>

          <div aria-live="polite">
            {estimate && (
              <p className="notice"><Clock size={20} weight="fill" />
                <span>Estimated arrival in <strong>{Math.round(estimate.lowMinutes)} to {Math.round(estimate.highMinutes)} minutes</strong></span>
              </p>
            )}
          </div>

          {error && (
            <p className="notice notice-error" role="alert"><WarningCircle size={20} weight="fill" /> {error}</p>
          )}
          {!isCustomer ? (
            <p className="notice">You're signed in with a {user.role} account. Sign in as a customer to order.</p>
          ) : !user ? (
            <button className="btn-primary place-order-btn" onClick={openSignIn}>Sign in to order</button>
          ) : (
            <button className="btn-primary place-order-btn" onClick={handlePlaceOrder} disabled={loading || !selected || needsArea}>
              {loading ? 'Placing order…' : !selected ? 'Add an address to order' : needsArea ? 'Choose your area to order' : 'Place order'}
            </button>
          )}
        </section>
      </div>
    </div>
  );
};

export default Checkout;
