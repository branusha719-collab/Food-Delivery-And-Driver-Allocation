import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowClockwise, MagnifyingGlass, Star, WarningCircle } from '@phosphor-icons/react';
import { DietMark } from '../components/Diet';
import Photo from '../components/Photo';
import { useAuth } from '../context/AuthContext';
import { getMyOrders } from '../services/api';
import { watchOrders } from '../services/live';
import { clock, dayAndTime, isFinished, isStopped, money, statusLabel, stepIndex, STEPS } from '../lib/order';
import { useReorder } from '../lib/useReorder';
import './ProfilePages.css';
import './Orders.css';

const TABS = [
  { id: 'all', label: 'All', test: () => true },
  { id: 'active', label: 'In progress', test: (o) => !isFinished(o.status) },
  { id: 'delivered', label: 'Delivered', test: (o) => o.status === 'DELIVERED' },
  { id: 'stopped', label: 'Cancelled', test: (o) => isStopped(o.status) },
];

const month = (date) => date.toLocaleDateString('en-IN', { month: 'long', year: 'numeric' });

/** The value that appears most often. */
const favourite = (values) => {
  const counts = new Map();
  values.forEach((value) => counts.set(value, (counts.get(value) || 0) + 1));
  return [...counts].sort((a, b) => b[1] - a[1])[0]?.[0];
};

/** Totals over delivered orders only: nothing was paid for the others. */
const Summary = ({ orders }) => {
  const delivered = orders.filter((o) => o.status === 'DELIVERED');
  if (!delivered.length) return null;
  const facts = [
    ['Delivered', delivered.length],
    ['Spent', money(delivered.reduce((sum, o) => sum + o.total, 0))],
    ['Ordered most from', favourite(delivered.map((o) => o.restaurant.name))],
    ['Favourite dish', favourite(delivered.flatMap((o) => o.items.flatMap((i) => Array(i.quantity).fill(i.name))))],
  ];
  return (
    <dl className="orders-summary">
      {facts.map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}
    </dl>
  );
};

const Progress = ({ order }) => (
  <div className="order-progress" role="img" aria-label={`Step ${stepIndex(order.status) + 1} of ${STEPS.length}`}>
    {STEPS.map((step, index) => <i key={step.status} className={index <= stepIndex(order.status) ? 'on' : ''} />)}
  </div>
);

const OrderCard = ({ order, busy, onReorder }) => {
  const active = !isFinished(order.status);
  const photos = order.items.filter((item) => item.image).slice(0, 4);
  return (
    <article className="past-order">
      <Link to={`/order/${order.id}`} className={`past-photos past-photos-${photos.length || 1}`} tabIndex={-1} aria-hidden="true">
        {photos.length ? photos.map((item) => <Photo key={item.id} src={item.image.replace(/\/preview$/, '')} fallback={item.image} name={item.name} className="past-photo" />)
          : <Photo src={order.restaurant.image} name={order.restaurant.name} className="past-photo" />}
      </Link>
      <div className="past-body">
        <div className="past-head">
          <h3><Link to={`/order/${order.id}`}>{order.restaurant.name}</Link></h3>
          <span className={`order-status ${order.status.toLowerCase()}`}>{statusLabel(order.status)}</span>
        </div>
        <p className="past-meta">{dayAndTime(order.placedAt)}. Order {order.code}</p>
        {active && <Progress order={order} />}
        {active && order.arrival && <p className="past-arrival">Estimated arrival {clock(order.arrival.from)} to {clock(order.arrival.to)}</p>}
        <ul>
          {order.items.map((item) => (
            <li key={item.id}><DietMark item={item} /><span>{item.quantity} × {item.name}</span><span>{money(item.total)}</span></li>
          ))}
        </ul>
        <div className="past-foot">
          <strong>{money(order.total)}</strong>
          {order.rating > 0 && <span className="past-rating"><Star size={16} weight="fill" /> You rated it {order.rating}</span>}
          <div className="past-actions">
            {active ? <Link to={`/order/${order.id}`} className="btn-primary">Track on map</Link> : (
              <>
                <Link to={`/order/${order.id}`} className="btn-quiet">
                  {order.status === 'DELIVERED' && !order.rating ? 'Details and rating' : 'Details'}
                </Link>
                <button className="btn-primary" disabled={busy} onClick={() => onReorder(order)}>
                  <ArrowClockwise size={17} weight="bold" /> {busy ? 'Checking menu…' : 'Order again'}
                </button>
              </>
            )}
          </div>
        </div>
      </div>
    </article>
  );
};

const Orders = () => {
  const { user, openSignIn } = useAuth();
  const [tab, setTab] = useState('all');
  const [query, setQuery] = useState('');
  const [orders, setOrders] = useState(null);
  const [error, setError] = useState('');
  const { reorder, busyId, error: reorderError } = useReorder();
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

  const groups = useMemo(() => {
    const words = query.trim().toLowerCase();
    const found = (orders || []).filter(TABS.find((t) => t.id === tab).test).filter((o) =>
      [o.restaurant.name, o.code, ...o.items.map((i) => i.name)].some((text) => text.toLowerCase().includes(words)));
    const active = found.filter((o) => !isFinished(o.status));
    const byMonth = new Map(active.length ? [['In progress', active]] : []);
    found.filter((o) => isFinished(o.status)).forEach((o) => {
      const name = month(o.placedAt);
      byMonth.set(name, [...(byMonth.get(name) || []), o]);
    });
    return [...byMonth];
  }, [orders, tab, query]);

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

  const problem = error || reorderError;
  return (
    <div className="orders-page">
      <h1>Your orders</h1>
      {orders && <Summary orders={orders} />}

      {orders?.length > 0 && (
        <div className="orders-tools">
          <div className="orders-filters" role="group" aria-label="Which orders">
            {TABS.map(({ id, label, test }) => (
              <button key={id} aria-pressed={tab === id} onClick={() => setTab(id)}
                className={`order-filter-btn ${tab === id ? 'active' : ''}`}>
                {label} <span>{orders.filter(test).length}</span>
              </button>
            ))}
          </div>
          <label className="orders-search">
            <MagnifyingGlass size={18} />
            <input type="search" placeholder="Search a dish or restaurant" aria-label="Search your orders"
              value={query} onChange={(e) => setQuery(e.target.value)} />
          </label>
        </div>
      )}

      {problem && (
        <p className="notice notice-error orders-error" role="alert"><WarningCircle size={20} weight="fill" />
          <span>{problem} {!orders && <button className="link-button" onClick={load}>Try again</button>}</span></p>
      )}
      {!orders && !error && <div className="skeleton orders-loading" role="status" aria-label="Loading your orders" />}
      {orders?.length === 0 && (
        <div className="orders-empty">
          <h3>You haven't ordered yet</h3>
          <p>Your orders show up here as soon as you place them, with a map to follow the driver.</p>
          <Link to="/" className="btn-primary">Find something to eat</Link>
        </div>
      )}
      {orders?.length > 0 && groups.length === 0 && (
        <div className="orders-empty">
          <h3>No orders here</h3>
          <p>{query ? `Nothing matches “${query}”.` : 'You have no orders of this kind.'}</p>
          <button className="btn-quiet" onClick={() => { setTab('all'); setQuery(''); }}>Show all orders</button>
        </div>
      )}

      {groups.map(([name, list]) => (
        <section key={name} className="orders-group">
          <h2>{name}</h2>
          {list.map((order) => <OrderCard key={order.id} order={order} busy={busyId === order.id} onReorder={reorder} />)}
        </section>
      ))}
    </div>
  );
};

export default Orders;
