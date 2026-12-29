import React, { Suspense, lazy, useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { motion } from 'motion/react';
import {
  ArrowClockwise, ChatCircleDots, Check, Copy, HouseLine, Money, Moped, Star, WarningCircle,
} from '@phosphor-icons/react';
import { OPEN_ASSISTANT } from '../components/Assistant';
import { DietMark } from '../components/Diet';
import Photo from '../components/Photo';
import RouteStrip from '../components/RouteStrip';
import RateOrder from '../components/RateOrder';
import { useAuth } from '../context/AuthContext';
import { cancelOrder, features, getOrder } from '../services/api';
import { watchOrders } from '../services/live';
import { areaName } from '../lib/areas';
import { kmBetween, pathKm, roadTo, splitAt } from '../lib/geo';
import { STEPS, clock, dayAndTime, isFinished, isStopped, money, stepIndex } from '../lib/order';
import { useReorder } from '../lib/useReorder';
import './OrderTracker.css';

const LiveMap = lazy(() => import('../components/LiveMap'));

const VEHICLES = { BIKE: 'bike', SCOOTER: 'scooter', CAR: 'car' };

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
  const range = `${clock(order.arrival.from)} to ${clock(order.arrival.to)}`;
  if (order.status === 'DELIVERED') {
    const minutes = Math.max(1, Math.round((order.times.DELIVERED - order.placedAt) / 60000));
    return <p className="arrival"><span>Delivered in</span><strong>{minutes} {minutes === 1 ? 'minute' : 'minutes'}</strong><span>We estimated {range}</span></p>;
  }
  // The page reloads the order every few seconds, so this changes by itself.
  const late = Date.now() > order.arrival.to;
  return (
    <p className="arrival">
      <span>{late ? 'Sorry, running late' : 'Estimated arrival'}</span>
      <strong>{late ? `Expected by ${clock(order.arrival.to)}` : range}</strong>
    </p>
  );
};

/** What the map shows right now, in words. */
const mapNote = (order, road) => {
  const { driverAt, driver, restaurant, destination, status } = order;
  if (status === 'DELIVERED') return ['Delivered', `From ${restaurant.name} to ${areaName(destination?.area) || 'you'}`];
  if (!driver) return ['No driver yet', 'You’ll see them here once your food is ready.'];
  if (!driverAt) return [driver.name, 'Their position isn’t available right now.'];
  const target = status === 'PICKED_UP' ? destination?.position : restaurant.position;
  const km = status === 'PICKED_UP' && road
    ? pathKm(splitAt(road, driverAt.position).ahead) : target && kmBetween(driverAt.position, target);
  const place = status === 'PICKED_UP' ? 'your area' : restaurant.name;
  const distance = km == null ? '' : km < 0.25 ? `Almost at ${place}` : `${km.toFixed(1)} km from ${place}`;
  const source = { simulated: 'Practice ride for a demo', area: 'Based on the area they chose' }[driverAt.source];
  return [distance || driver.name, source || 'Live from the driver’s phone'];
};

const TrackingMap = ({ order }) => {
  const [road, setRoad] = useState(null);
  const ends = [order.restaurant.position, order.destination?.position].join('|');
  useEffect(() => {
    let current = true;
    roadTo(order).then((path) => current && setRoad(path));
    return () => { current = false; };
    // The order reloads often; the road only changes with its two ends.
  }, [ends]);
  const [title, text] = mapNote(order, road);
  return (
    <section className="tracker-map" aria-label="Live map">
      <Suspense fallback={<div className="skeleton tracker-map-loading" />}><LiveMap order={order} road={road} /></Suspense>
      <p className="map-note"><Moped size={24} weight="fill" /><span><strong>{title}</strong>{text}</span></p>
    </section>
  );
};

const Steps = ({ order, finished }) => {
  const current = stepIndex(order.status);
  return (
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
  );
};

const Docket = ({ order }) => {
  const [copied, setCopied] = useState(false);
  const copy = () => navigator.clipboard?.writeText(order.code).then(() => setCopied(true)).catch(() => {});
  const count = order.items.reduce((sum, item) => sum + item.quantity, 0);
  return (
    <aside className="docket">
      <div className="docket-head">
        <h2>Order {order.code}</h2>
        <button className="docket-copy" onClick={copy} aria-label="Copy the order code">
          {copied ? <Check size={18} weight="bold" /> : <Copy size={18} />}
        </button>
      </div>
      <p className="docket-meta">
        <Link to={`/restaurant/${order.restaurant.number}`}>{order.restaurant.name}</Link><br />{dayAndTime(order.placedAt)}
      </p>
      <ul>
        {order.items.map((item) => (
          <li key={item.id}>
            <Photo src={item.image} name={item.name} className="docket-photo" />
            <span className="docket-dish">
              <strong><DietMark item={item} /> {item.name}</strong>
              <span>{item.quantity} × {money(item.price)}</span>
            </span>
            <span className="docket-price">{money(item.total)}</span>
          </li>
        ))}
      </ul>
      <dl>
        <div><dt>{count} {count === 1 ? 'item' : 'items'}</dt><dd>{money(order.subtotal)}</dd></div>
        <div><dt>Delivery</dt><dd>{money(order.deliveryFee)}</dd></div>
        <div className="docket-total"><dt>Total</dt><dd>{money(order.total)}</dd></div>
      </dl>
    </aside>
  );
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
  const { reorder, busyId, error: reorderError } = useReorder();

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
  const stopped = isStopped(order.status);
  const canCancel = features.cancelOrder && ['PLACED', 'RESTAURANT_ACCEPTED'].includes(order.status);
  const isCustomer = user?.role === 'customer';
  const problem = cancelError || reorderError;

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
    <>
      <header className={`tracker-top bleed ${stopped ? 'tracker-stopped' : ''}`}>
        <div className="tracker-top-inner">
          <div aria-live="polite">
            <motion.div key={order.status} initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.45, ease: [0.22, 1, 0.36, 1] }}>
              <h1>{title}</h1>
              <p className="tracker-detail">{detail}</p>
            </motion.div>
          </div>
          {!stopped && <Arrival order={order} />}
        </div>
      </header>

      <div className="tracker">
        <section className="tracker-main">
          {stopped && order.reason && (
            <p className="notice notice-error"><WarningCircle size={20} weight="fill" /> Reason: {order.reason}</p>
          )}
          {!stopped && (order.restaurant.position ? <TrackingMap order={order} /> : (
            <RouteStrip status={order.status} from={<strong>{order.restaurant.name}</strong>}
              to={<><strong>Your address</strong>{order.address}</>} />
          ))}

          {!finished && (error || live === false) && (
            <p className="notice" role="status">
              Live updates are paused. This page still checks for changes every few seconds.
            </p>
          )}

          {order.status === 'DELIVERED' && features.reviews && isCustomer && (order.rating
            ? <p className="tracker-rated"><Star size={20} weight="fill" /> You gave this order {order.rating} out of 5.</p>
            : <RateOrder orderId={order.id} />)}

          <div className={`tracker-columns ${stopped ? 'tracker-single' : ''}`}>
            {!stopped && (
              <section>
                <h2>Progress</h2>
                <Steps order={order} finished={finished} />
              </section>
            )}
            <section>
              <h2>Details</h2>
              <ul className="facts">
                {order.driver && (
                  <li>
                    <span className="fact-icon fact-initial" aria-hidden="true">{order.driver.name[0]}</span>
                    <span><strong>{order.driver.name}</strong>
                      Your driver, on a {VEHICLES[order.driver.vehicleType] || 'vehicle'}
                      {order.driver.rating > 0 && `, rated ${order.driver.rating.toFixed(1)}`}</span>
                  </li>
                )}
                <li>
                  <span className="fact-icon"><HouseLine size={22} weight="fill" /></span>
                  <span><strong>Deliver to</strong>{order.address}
                    {order.destination && <em>The map shows the middle of {areaName(order.destination.area)}, not your door.</em>}</span>
                </li>
                <li>
                  <span className="fact-icon"><Money size={22} weight="fill" /></span>
                  <span><strong>{stopped ? 'Nothing to pay' : order.status === 'DELIVERED' ? `${money(order.total)} paid on delivery` : `${money(order.total)} to pay on delivery`}</strong>
                    {!stopped && order.status !== 'DELIVERED' && 'Pay the driver when your food arrives.'}</span>
                </li>
              </ul>
            </section>
          </div>

          {problem && <p className="notice notice-error" role="alert"><WarningCircle size={20} weight="fill" /> {problem}</p>}
          <div className="tracker-actions">
            {canCancel && confirming ? (
              <>
                <button className="btn-danger" onClick={handleCancel} disabled={cancelling}>
                  {cancelling ? 'Cancelling…' : 'Yes, cancel order'}
                </button>
                <button className="btn-quiet" onClick={() => setConfirming(false)} disabled={cancelling}>Keep order</button>
              </>
            ) : (
              <>
                {finished && isCustomer && (
                  <button className="btn-primary" disabled={Boolean(busyId)} onClick={() => reorder(order)}>
                    <ArrowClockwise size={18} weight="bold" /> {busyId ? 'Checking menu…' : 'Order again'}
                  </button>
                )}
                {features.assistant && (
                  <button className="btn-quiet" onClick={() => window.dispatchEvent(new Event(OPEN_ASSISTANT))}>
                    <ChatCircleDots size={18} weight="fill" /> Get help
                  </button>
                )}
                {stopped && <Link to="/" className="btn-quiet">Find another restaurant</Link>}
                {canCancel && <button className="btn-quiet" onClick={() => setConfirming(true)}>Cancel order</button>}
              </>
            )}
          </div>
        </section>

        <Docket order={order} />
      </div>
    </>
  );
};

export default OrderTracker;
