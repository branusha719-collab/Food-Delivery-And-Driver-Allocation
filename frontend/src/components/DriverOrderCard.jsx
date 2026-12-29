import React, { useState } from 'react';
import { NavigationArrow } from '@phosphor-icons/react';
import RouteStrip from './RouteStrip';
import { WhyThisOrder } from './FairDispatch';
import { features } from '../services/api';
import { money } from '../lib/order';

const directionsTo = (place) =>
  `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(place)}`;

const DriverOrderCard = ({ order, busy, ride, decision, language, onAccept, onDecline, onPickedUp, onDelivered }) => {
  const [confirming, setConfirming] = useState(false);
  const collected = order.status === 'PICKED_UP';
  const needsAnswer = features.acceptDelivery && !collected && !order.accepted;
  const { restaurant } = order;

  const title = needsAnswer
    ? `New delivery from ${restaurant.name}`
    : collected ? 'Deliver to the customer' : `Collect from ${restaurant.name}`;
  const destination = collected
    ? order.address
    : [restaurant.name, restaurant.address].filter(Boolean).join(', ');

  return (
    <article className="job">
      <header>
        <h2>{title}</h2>
        <span className="job-code">Order <strong>{order.code}</strong></span>
      </header>

      <RouteStrip
        status={order.status}
        from={<><strong>{restaurant.name}</strong>{restaurant.address}</>}
        to={<><strong>Customer</strong>{order.address}</>}
      />

      <div className="job-info">
        <div>
          <h3>{collected ? 'In the bag' : 'Check the bag'}</h3>
          <ul>
            {order.items.map((item) => (
              <li key={item.id}><strong>{item.quantity}</strong> {item.name}</li>
            ))}
          </ul>
        </div>
        <div>
          <h3>Collect on delivery</h3>
          <p className="job-amount">{money(order.total)}</p>
        </div>
      </div>

      {!collected && <WhyThisOrder decision={decision} language={language} />}

      <div className="job-actions">
        {needsAnswer && (
          <>
            <button className="btn-primary" disabled={busy} onClick={() => onAccept(order)}>Accept delivery</button>
            <button className="btn-quiet" disabled={busy} onClick={() => onDecline(order)}>Decline</button>
          </>
        )}
        {!needsAnswer && !collected && (
          <button className="btn-primary" disabled={busy} onClick={() => onPickedUp(order)}>
            I've picked it up
          </button>
        )}
        {collected && !confirming && (
          <button className="btn-primary" disabled={busy} onClick={() => setConfirming(true)}>
            Mark as delivered
          </button>
        )}
        {collected && confirming && (
          <>
            <button className="btn-primary" disabled={busy} onClick={() => onDelivered(order)}>
              Yes, it's delivered
            </button>
            <button className="btn-quiet" disabled={busy} onClick={() => setConfirming(false)}>Not yet</button>
          </>
        )}
        {!needsAnswer && !confirming && (
          <a className="btn-quiet" href={directionsTo(destination)} target="_blank" rel="noreferrer">
            <NavigationArrow size={18} weight="fill" /> Directions
          </a>
        )}
      </div>

      {ride && !needsAnswer && (
        <p className="job-practice">
          {ride.riding === `${order.id}-${order.status}`
            ? <>Practice ride running. The customer sees it move. <button className="link-button" onClick={ride.stop}>Stop</button></>
            : <>Showing this at a desk? <button className="link-button" onClick={() => ride.start(order)}>Start a practice ride</button></>}
        </p>
      )}
    </article>
  );
};

export default DriverOrderCard;
