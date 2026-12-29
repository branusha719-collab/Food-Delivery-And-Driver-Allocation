import React, { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { WarningCircle } from '@phosphor-icons/react';
import { useAuth } from '../context/AuthContext';
import { useCart } from '../context/CartContext';
import { getMyOrders, getRestaurantOfOrder } from '../services/api';
import { watchOrders } from '../services/live';
import { dayAndTime, isFinished, money, statusLabel } from '../lib/order';
import './ProfilePages.css';

const Orders = () => {
  const { user, openSignIn } = useAuth();
  const cart = useCart();
  const navigate = useNavigate();
  const [filter, setFilter] = useState('active');
  const [orders, setOrders] = useState(null);
  const [error, setError] = useState('');
  const [reordering, setReordering] = useState(null);
  const userId = user?.id;

  const load = useCallback(async () => {
    try {
      setOrders(await getMyOrders());
      setError('');
    } catch (err) {
      setError(err.message);
    }
  }, []);

  useEffect(() => {
    setOrders(null);
    if (!userId) return undefined;
    load();
    return watchOrders({ onChange: load });
  }, [userId, load]);

  // Rebuilds the cart from today's menu, so prices and availability are current.
  const reorder = async (order) => {
    setReordering(order.id);
    setError('');
    try {
      const restaurant = await getRestaurantOfOrder(order);
      const lines = order.items.flatMap(({ id, quantity }) => {
        const dish = restaurant.menu.find((item) => item.id === id && item.available);
        return dish ? [{ id, name: dish.name, price: dish.price, quantity }] : [];
      });
      if (lines.length < order.items.length) {
        throw new Error(`Some of these dishes aren't available at ${restaurant.name} right now. Open the menu to choose others.`);
      }
      cart.replace(restaurant, lines);
      navigate('/order/checkout');
    } catch (err) {
      setError(err.message);
      setReordering(null);
    }
  };

  if (!user) {
    return (
      <div className="profile-page">
        <div className="profile-page-header">
          <h1>Your orders</h1>
          <p className="subtitle">Sign in to see your orders and track deliveries.</p>
        </div>
        <button className="btn-primary" onClick={openSignIn}>Sign in</button>
      </div>
    );
  }

  const shown = (orders || []).filter((o) => isFinished(o.status) === (filter === 'history'));

  return (
    <div className="profile-page">
      <div className="profile-page-header">
        <h1>Your orders</h1>
      </div>

      <div className="orders-filters">
        {[['active', 'In progress'], ['history', 'Past orders']].map(([value, label]) => (
          <button key={value} aria-pressed={filter === value}
            className={`order-filter-btn ${filter === value ? 'active' : ''}`} onClick={() => setFilter(value)}>
            {label}
          </button>
        ))}
      </div>

      {error && (
        <p className="notice notice-error orders-error" role="alert"><WarningCircle size={20} weight="fill" />
          <span>{error} {!orders && <button className="link-button" onClick={load}>Try again</button>}</span></p>
      )}
      {!orders && !error && <p>Loading your orders…</p>}
      {orders && shown.length === 0 && (
        <div className="orders-empty">
          <h3>{filter === 'active' ? 'Nothing on its way' : 'No past orders yet'}</h3>
          <p>{filter === 'active' ? 'Orders show up here as soon as you place them.' : 'Delivered and cancelled orders are kept here.'}</p>
          <Link to="/" className="btn-primary">Find something to eat</Link>
        </div>
      )}

      <div className="orders-list">
        {shown.map((order) => (
          <div key={order.id} className="order-card">
            <div className="order-card-top">
              <div className="order-restaurant-info">
                <h3>{order.restaurant.name}</h3>
                <span className={`order-status ${order.status.toLowerCase()}`}>{statusLabel(order.status)}</span>
              </div>
              <span className="order-date">{dayAndTime(order.placedAt)}</span>
            </div>
            <div className="order-items-list">
              {order.items.map((item) => (
                <span key={item.id} className="order-item-name">{item.quantity} × {item.name}</span>
              ))}
            </div>
            <div className="order-card-bottom">
              <span className="order-total">{money(order.total)}</span>
              <span className="order-id">Order {order.code}</span>
              <div className="order-actions">
                {filter === 'active' ? (
                  <Link to={`/order/${order.id}`} className="btn-primary">Track order</Link>
                ) : (
                  <>
                    <Link to={`/order/${order.id}`} className="btn-quiet">Details</Link>
                    <button className="btn-primary" disabled={reordering === order.id} onClick={() => reorder(order)}>
                      {reordering === order.id ? 'Checking menu…' : 'Order again'}
                    </button>
                  </>
                )}
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};

export default Orders;
