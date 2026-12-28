import React, { useState } from 'react';
import { Star } from '@phosphor-icons/react';
import { rateOrder } from '../services/api';

const RateOrder = ({ orderId }) => {
  const [rating, setRating] = useState(0);
  const [preview, setPreview] = useState(0);
  const [message, setMessage] = useState('');
  const [closed, setClosed] = useState(false);

  const rate = async (stars) => {
    setRating(stars);
    setClosed(true);
    try {
      await rateOrder(orderId, stars);
      setMessage('Thanks for rating.');
    } catch (err) {
      setRating(0);
      setMessage(err.status === 409 ? "You've already rated this order." : err.message);
      if (err.status !== 409) setClosed(false);
    }
  };

  return (
    <div className="rate">
      {!closed && <span className="rate-label">Rate this order</span>}
      {(!closed || rating > 0) && (
        <span className="rate-stars" onMouseLeave={() => setPreview(0)}>
          {[1, 2, 3, 4, 5].map((stars) => (
            <button key={stars} type="button" disabled={closed}
              aria-label={`${stars} star${stars > 1 ? 's' : ''}`}
              onMouseEnter={() => setPreview(stars)} onClick={() => rate(stars)}>
              <Star size={24} weight={stars <= (preview || rating) ? 'fill' : 'regular'} />
            </button>
          ))}
        </span>
      )}
      <span role="status">{message}</span>
    </div>
  );
};

export default RateOrder;
