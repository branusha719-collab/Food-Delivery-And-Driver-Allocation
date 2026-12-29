import React, { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { motion } from 'motion/react';
import { Check, Clock, Star, WarningCircle } from '@phosphor-icons/react';
import RouteStrip from '../components/RouteStrip';
import RateOrder from '../components/RateOrder';
import { useAuth } from '../context/AuthContext';
import { cancelOrder, features, getOrder } from '../services/api';
import { watchOrders } from '../services/live';
import { STEPS, clock, dayAndTime, isFinished, isStopped, money, stepIndex } from '../lib/order';
import './OrderTracker.css';

const VEHICLES = { BIKE: 'Bike', SCOOTER: 'Scooter', CAR: 'Car' };

const headline = (order) => {
  const { name } = order.restaurant;
  const driver = order.driver?.name || 'Your driver';
  switch (order.status) {
    case 'PLACED': return ['Waiting for the restaurant', `${name} has your order and will confirm it shortly.`];
    case 'RESTAURANT_ACCEPTED': return ['Order accepted', `${name} will start cooking soon.`];
    case 'PREPARING': return ['Your food is being cooked', `The kitchen at ${name} is on it.`];
    case 'READY': return ['Ready for pickup', "Your food is packed. We're finding a driver."];
    case 'DRIVER_ASSIGNED': return ['Driver heading to the restaurant', `${driver} is collecting your order from ${name}.`];
    case 'PICKED_UP': return ['On the way to you', `${driver} has your food. Keep ${money(order.total)} ready.`];
    case 'DELIVERED': return ['Delivered', `Handed over at ${clock(order.times.DELIVERED)}. Enjoy your meal.`];
    case 'REJECTED': return ["The restaurant couldn't take this order", 'Nothing will be delivered, and you have nothing to pay.'];
    default: return ['Order cancelled', 'Nothing will be delivered, and you have nothing to pay.'];
  }
};

/** Says "estimated", because it is: the range comes from a model, not from the driver's position. */
const Arrival = ({ order }) => {
  if (!order.arrival) return null;
  const range = `${clock(order.arrival.from)} and ${clock(order.arrival.to)}`;
  if (order.status === 'DELIVERED') {
    const minutes = Math.max(1, Math.round((order.times.DELIVERED - order.placedAt) / 60000));
    return <p className="tracker-detail">It took {minutes} {minutes === 1 ? 'minute' : 'minutes'}. We estimated between {range}.</p>;
  }
  // The page reloads the order every few seconds, so this appears by itself.
  return Date.now() > order.arrival.to
    ? <p className="notice"><Clock size={20} weight="fill" /> Sorry, your order is running late. We estimated it would arrive by {clock(order.arrival.to)}.</p>
    : <p className="notice"><Clock size={20} weight="fill" /> <span>Estimated arrival between <strong>{range}</strong></span></p>;
};

const OrderTracker = () => {
  const { id } = useParams();
  const { user, openSignIn } = useAuth();
  const [order, setOrder] = useState(null);
  const [error, setError] = useState(null);
  const [live, setLive] = useState(null); // null until the first connection result
  const [confirming, setConfirming] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [cancelError, setCancelError] = useState('');

  const load = useCallback(async () => {
    try {
      setOrder(await getOrder(id));
      setError(null);
    } catch (err) {
      setError(err);
    }
  }, [id]);

  // Reload when the person signs in, or opens a different order.
  useEffect(() => {
    setOrder(null);
    load();
  }, [load, user?.id]);

  const finished = order ? isFinished(order.status) : false;
  const loaded = Boolean(order);
  useEffect(() => {
    if (!loaded || finished) return undefined;
    return watchOrders({ orderId: id, onChange: load, onConnection: setLive });
  }, [id, load, loaded, finished]);

  if (!order) {
    if (!error) return <div className="tracker" aria-busy="true"><p>Loading your order…</p></div>;
    const signedOut = error.status === 401;
    return (
      <div className="tracker tracker-empty">
        <h1>{signedOut ? 'Sign in to track this order' : "We couldn't open this order"}</h1>
        {!signedOut && <p>{error.message}</p>}
        <div className="tracker-actions">
          {signedOut
            ? <button className="btn-primary" onClick={openSignIn}>Sign in</button>
            : <button className="btn-primary" onClick={load}>Try again</button>}
          <Link to="/profile/orders" className="btn-quiet">See your orders</Link>
        </div>
      </div>
    );
  }

  const [title, detail] = headline(order);
  const current = stepIndex(order.status);
  const canCancel = features.cancelOrder && ['PLACED', 'RESTAURANT_ACCEPTED'].includes(order.status);

  const handleCancel = async () => {
    setCancelling(true);
    setCancelError('');
    try {
      await cancelOrder(order.id);
    } catch (err) {
      setCancelError(err.status === 409
        ? "The restaurant has already started on this order, so it can't be cancelled." : err.message);
    }
    await load();
    setCancelling(false);
    setConfirming(false);
  };

  return (
    <div className="tracker">
      <section className="tracker-main">
        <div aria-live="polite">
          <motion.div key={order.status} initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.45, ease: [0.22, 1, 0.36, 1] }}>
            <h1>{title}</h1>
            <p className="tracker-detail">{detail}</p>
          </motion.div>
        </div>

        {!isStopped(order.status) && <Arrival order={order} />}

        {isStopped(order.status) ? (
          <>
            {order.reason && (
              <p className="notice notice-error"><WarningCircle size={20} weight="fill" /> Reason: {order.reason}</p>
            )}
            <Link to="/" className="btn-primary">Find another restaurant</Link>
          </>
        ) : (
          <>
            <RouteStrip
              status={order.status}
              from={<strong>{order.restaurant.name}</strong>}
              to={<><strong>Your address</strong>{order.address}</>}
            />

            {!finished && (error || live === false) && (
              <p className="notice" role="status">
                Live updates are paused. This page still checks for changes every few seconds.
              </p>
            )}

            {order.driver && (
              <div className="tracker-driver">
                <span className="tracker-initial" aria-hidden="true">{order.driver.name[0]}</span>
                <div>
                  <strong>{order.driver.name}</strong>
                  <span>Your driver, on a {(VEHICLES[order.driver.vehicleType] || 'vehicle').toLowerCase()}</span>
                </div>
                {order.driver.rating > 0 && (
                  <span className="tracker-rating"><Star size={16} weight="fill" /> {order.driver.rating.toFixed(1)}</span>
                )}
              </div>
            )}

            {order.status === 'DELIVERED' && features.reviews && <RateOrder orderId={order.id} />}

            <ol className="steps">
              {STEPS.map((step, index) => {
                const state = index < current || finished ? 'done' : index === current ? 'now' : 'next';
                return (
                  <li key={step.status} className={`step step-${state}`} aria-current={state === 'now' ? 'step' : undefined}>
                    <span className="step-mark">{state === 'done' && <Check size={12} weight="bold" />}</span>
                    <span className="step-label">{step.label}</span>
                    {index <= current && order.times[step.status] && (
                      <time dateTime={order.times[step.status].toISOString()}>{clock(order.times[step.status])}</time>
                    )}
                  </li>
                );
              })}
            </ol>
          </>
        )}

        {cancelError && <p className="notice notice-error" role="alert"><WarningCircle size={20} weight="fill" /> {cancelError}</p>}
        {canCancel && (confirming ? (
          <div className="tracker-actions">
            <button className="btn-danger" onClick={handleCancel} disabled={cancelling}>
              {cancelling ? 'Cancelling…' : 'Yes, cancel order'}
            </button>
            <button className="btn-quiet" onClick={() => setConfirming(false)} disabled={cancelling}>Keep order</button>
          </div>
        ) : (
          <button className="btn-quiet" onClick={() => setConfirming(true)}>Cancel order</button>
        ))}
      </section>

      <aside className="docket">
        <h2>Order {order.code}</h2>
        <p className="docket-meta">{order.restaurant.name}<br />{dayAndTime(order.placedAt)}</p>
        <ul>
          {order.items.map((item) => (
            <li key={item.id}>
              <span className="docket-qty">{item.quantity}</span>
              <span>{item.name}</span>
              <span className="docket-price">{money(item.total)}</span>
            </li>
          ))}
        </ul>
        <dl>
          <div><dt>Items</dt><dd>{money(order.subtotal)}</dd></div>
          <div><dt>Delivery</dt><dd>{money(order.deliveryFee)}</dd></div>
          <div className="docket-total"><dt>Total</dt><dd>{money(order.total)}</dd></div>
        </dl>
      </aside>
    </div>
  );
};

export default OrderTracker;
