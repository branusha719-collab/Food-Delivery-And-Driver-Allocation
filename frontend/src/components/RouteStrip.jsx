import React from 'react';
import { CookingPot, HouseLine, Moped } from '@phosphor-icons/react';
import { statusLabel } from '../lib/order';
import './RouteStrip.css';

// How far along the road the rider is drawn at each stage. The app has no GPS
// feed, so this shows the stage of the delivery and not a live position.
const PROGRESS = { PICKED_UP: 50, DELIVERED: 100 };

/** The road from the restaurant to the door. Customer and driver see the same one. */
const RouteStrip = ({ status, from, to }) => {
  const progress = PROGRESS[status] ?? 0;
  const approaching = status === 'DRIVER_ASSIGNED'; // on the way to the restaurant
  const rider = <span className="route-rider"><Moped size={26} weight="fill" /></span>;
  return (
    <div className={`route ${approaching ? 'route-approaching' : ''}`} style={{ '--progress': progress }}>
      <div className="route-road" role="img" aria-label={`Delivery stage: ${statusLabel(status)}`}>
        {approaching && <span className="route-approach">{rider}</span>}
        <span className={`route-stop ${progress === 0 ? 'here' : 'passed'}`}>
          <CookingPot size={22} weight="fill" />
        </span>
        <span className="route-line">
          <span className="route-done" />
          {status === 'PICKED_UP' && rider}
        </span>
        <span className={`route-stop ${progress === 100 ? 'here' : ''}`}>
          <HouseLine size={22} weight="fill" />
        </span>
      </div>
      <div className="route-ends">
        <div>{from}</div>
        <div>{to}</div>
      </div>
    </div>
  );
};

export default RouteStrip;
