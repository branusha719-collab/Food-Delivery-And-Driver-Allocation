import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Navigate } from 'react-router-dom';
import { CheckCircle, SignOut, WarningCircle } from '@phosphor-icons/react';
import DriverLocation from '../components/DriverLocation';
import FairDispatch, { useDriverLanguage } from '../components/FairDispatch';
import DriverOrderCard from '../components/DriverOrderCard';
import { useAuth } from '../context/AuthContext';
import {
  acceptDelivery, declineDelivery, driverIdOf, getAssignedOrders, getDecisions,
  getDriverProfile, updateDriverAvailability, updateOrderStatus,
} from '../services/driverApi';
import { features } from '../services/api';
import { watchOrders } from '../services/live';
import { useDriverLocation } from '../lib/driverLocation';
import { usePracticeRide } from '../lib/usePracticeRide';
import { clock, isToday } from '../lib/order';
import './Driver.css';
import Logo from '../components/Logo';

const Dashboard = ({ user, logout }) => {
  const [online, setOnline] = useState(null); // null: the server couldn't tell us
  const [profileLoaded, setProfileLoaded] = useState(false);
  const [orders, setOrders] = useState(null);
  const [busyId, setBusyId] = useState(null);
  const [message, setMessage] = useState(null); // { text, isError }
  const [loadError, setLoadError] = useState('');
  const [decisions, setDecisions] = useState(null);
  const [language, setLanguage] = useDriverLanguage();
  const knownIds = useRef(null);

  const say = (text) => setMessage({ text, isError: false });
  const fail = (err) => setMessage({ text: err.message, isError: true });

  const ride = usePracticeRide(fail);
  const delivering = (orders || []).some((o) => ['DRIVER_ASSIGNED', 'PICKED_UP'].includes(o.status));
  const location = useDriverLocation(user.id, features.areas && online, { delivering, paused: Boolean(ride.riding) });

  // Extra information: the deliveries stay usable when it can't be loaded.
  const loadDecisions = useCallback(() => (features.fairDispatch
    ? getDecisions().then(setDecisions).catch(() => {}) : undefined), []);

  const load = useCallback(async () => {
    loadDecisions();
    try {
      const latest = await getAssignedOrders(user);
      const assigned = latest.filter((o) => o.status === 'DRIVER_ASSIGNED');
      const isNew = knownIds.current && assigned.find((o) => !knownIds.current.has(o.id));
      if (isNew) setMessage({ text: `New delivery from ${isNew.restaurant.name}.`, isError: false });
      knownIds.current = new Set(latest.map((o) => o.id));
      setOrders(latest);
      setLoadError('');
    } catch (err) {
      setLoadError(err.message);
    }
  }, [user, loadDecisions]);

  useEffect(() => {
    getDriverProfile()
      .then((profile) => setOnline(Boolean(profile.isOnline)))
      .catch(() => setOnline(null))
      .finally(() => setProfileLoaded(true));
    load();
    return watchOrders({ driverId: driverIdOf(user), onChange: load });
  }, [user, load]);

  const active = (orders || [])
    .filter((o) => o.status === 'DRIVER_ASSIGNED' || o.status === 'PICKED_UP')
    // Food already in the bag comes first, then the longest waiting.
    .sort((a, b) => (b.status === 'PICKED_UP') - (a.status === 'PICKED_UP') || a.placedAt - b.placedAt);
  const deliveredToday = (orders || [])
    .filter((o) => o.status === 'DELIVERED' && isToday(o.times.DELIVERED))
    .sort((a, b) => b.times.DELIVERED - a.times.DELIVERED);

  // A practice ride goes on to the customer after pickup, and ends with the delivery.
  useEffect(() => {
    if (!ride.riding || !orders) return;
    const order = active.find((o) => ride.riding.startsWith(o.id));
    if (!order) ride.stop();
    else if (ride.riding !== `${order.id}-${order.status}`) ride.start(order);
  }, [orders]);

  // Keeps the count visible when the driver is in another tab.
  useEffect(() => {
    const title = document.title;
    document.title = active.length ? `(${active.length}) Deliveries – Foodgy` : 'Deliveries – Foodgy';
    return () => { document.title = title; };
  }, [active.length]);

  const act = async (order, action, done) => {
    setBusyId(order.id);
    try {
      await action(order.id);
      say(done);
    } catch (err) {
      fail(err);
    }
    await load();
    setBusyId(null);
  };

  const toggleOnline = async () => {
    setBusyId('availability');
    try {
      // First where, then online: waiting orders are handed out the moment a driver comes online.
      if (!online && features.areas) await location.share();
      const driver = await updateDriverAvailability(!online);
      setOnline(Boolean(driver.isOnline));
      setMessage(null);
      await load();
    } catch (err) {
      fail(err);
    }
    setBusyId(null);
  };

  return (
    <div className="driver">
      <header className="driver-bar">
        <Logo className="brand-logo-text" />
        <span className="driver-name">{user.name}</span>
        <button className="driver-signout" aria-label="Sign out" onClick={logout}>
          <SignOut size={20} /> <span>Sign out</span>
        </button>
      </header>

      <main className="driver-main">
        {profileLoaded && (online === null ? (
          <p className="notice">
            Your online status isn't available from the server right now. Deliveries assigned to you still appear here.
          </p>
        ) : (
          <section className={`shift ${online ? 'shift-on' : ''}`}>
            <div>
              <h1>{online ? "You're online" : "You're offline"}</h1>
              <p>{online ? 'New deliveries are sent to you automatically.' : 'Go online to get deliveries.'}</p>
            </div>
            <button role="switch" aria-checked={online} aria-label="Online" className="shift-switch"
              onClick={toggleOnline} disabled={busyId === 'availability'}>
              <span />
            </button>
          </section>
        ))}

        {features.areas && profileLoaded && online !== null && (
          <DriverLocation area={location.area} status={location.status} onChoose={location.choose} />
        )}

        <div role="status">
          {message && (
            <p className={`notice ${message.isError ? 'notice-error' : 'notice-ok'}`}>
              {message.isError ? <WarningCircle size={20} weight="fill" /> : <CheckCircle size={20} weight="fill" />}
              {message.text}
            </p>
          )}
        </div>
        {loadError && (
          <p className="notice notice-error" role="alert">
            <WarningCircle size={20} weight="fill" />
            <span>{loadError} <button className="link-button" onClick={load}>Try again</button></span>
          </p>
        )}

        {!orders && !loadError && <p>Loading your deliveries…</p>}

        {orders && active.length === 0 && (
          <section className="driver-empty">
            <h2>No deliveries right now</h2>
            <p>{online === false
              ? "You won't get any until you go online."
              : 'The next one will show up here by itself. No need to refresh.'}</p>
          </section>
        )}

        {active.map((order) => (
          <DriverOrderCard
            key={`${order.id}-${order.status}`}
            order={order}
            busy={busyId === order.id}
            language={language}
            decision={decisions?.items.find((d) => d.orderId === order.id)}
            ride={features.areas && order.destination ? ride : null}
            onAccept={(o) => act(o, acceptDelivery, `Accepted. Head to ${o.restaurant.name}.`)}
            onDecline={(o) => act(o, declineDelivery, "Declined. We'll offer it to another driver.")}
            onPickedUp={(o) => act(o, (id) => updateOrderStatus(id, 'PICKED_UP'), 'Picked up. The customer can follow you on the map.')}
            onDelivered={(o) => act(o, (id) => updateOrderStatus(id, 'DELIVERED'), `Order ${o.code} delivered.`)}
          />
        ))}

        {decisions && (
          <FairDispatch data={decisions} language={language} onLanguage={setLanguage} onAsked={loadDecisions} />
        )}

        {deliveredToday.length > 0 && (
          <section className="driver-done">
            <h2>Delivered today: {deliveredToday.length}</h2>
            <ul>
              {deliveredToday.map((order) => (
                <li key={order.id}>
                  <time>{clock(order.times.DELIVERED)}</time>
                  <span><strong>{order.restaurant.name}</strong>{order.address}</span>
                  <span className="job-code">{order.code}</span>
                </li>
              ))}
            </ul>
          </section>
        )}
      </main>
    </div>
  );
};

const DriverDashboard = () => {
  const { user, logout } = useAuth();
  if (user?.role !== 'driver') return <Navigate to="/driver/login" replace />;
  return <Dashboard user={user} logout={logout} />;
};

export default DriverDashboard;
