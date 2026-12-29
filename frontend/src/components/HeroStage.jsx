import React, { useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { useReducedMotion } from 'motion/react';
import { useCart } from '../context/CartContext';
import { money } from '../lib/order';
import './HeroStage.css';

const BURGER_ID = '53085'; // the dish in the film
const TOGETHER_FROM = 0.27; // parts of the film: the layers come together,
const APART_FROM = 0.8;     // and fly apart again
const LABELS_FROM = 0.9;

// What the film shows, top to bottom. `y` is the height of the layer in percent of the picture.
const LAYERS = [
  { name: 'Red onion', y: 26, side: 'right' },
  { name: 'Chilli sauce', y: 33, side: 'left' },
  { name: 'Halloumi', y: 41, side: 'right' },
  { name: 'Chicken', y: 53, side: 'left' },
  { name: 'Tomato', y: 62, side: 'right' },
  { name: 'Lettuce', y: 71, side: 'left' },
];

const findDish = (restaurants) => {
  for (const restaurant of restaurants) {
    const dish = restaurant.menu.find((item) => String(item.id) === BURGER_ID && item.available);
    if (dish) return { restaurant, dish };
  }
  return null;
};

/** A burger that flies apart, shows what is inside and slams together again. */
const HeroStage = ({ restaurants, onBrowse }) => {
  const still = useReducedMotion();
  const cart = useCart();
  const film = useRef(null);
  const [labels, setLabels] = useState(false);
  const pick = useMemo(() => findDish(restaurants), [restaurants]);

  const followFilm = () => {
    const at = film.current.currentTime / film.current.duration;
    setLabels(at < TOGETHER_FROM - 0.03 || at > LABELS_FROM);
  };

  /** Tapping the burger takes it apart straight away. */
  const takeApart = () => {
    const video = film.current;
    if (!video.duration) return;
    const at = video.currentTime / video.duration;
    if (at > TOGETHER_FROM && at < APART_FROM) video.currentTime = APART_FROM * video.duration;
    video.play().catch(() => {}); // the browser may refuse; the picture stays
  };

  return (
    <section className="hero bleed">
      <div className="hero-inner">
        <div className="hero-copy">
          <h1>Hungry? It's already on the way.</h1>
          {pick && (
            <p className="hero-dish">
              <Link to={`/restaurant/${pick.restaurant.id}`}>{pick.dish.name}</Link>
              <span>{pick.restaurant.name}, {pick.restaurant.deliveryTime}</span>
            </p>
          )}
          <div className="hero-actions">
            {pick && (
              <button className="hero-add" onClick={() => cart.add(pick.restaurant, pick.dish)}>
                Add for {money(pick.dish.price)}
              </button>
            )}
            <button className="hero-browse" onClick={onBrowse}>See restaurants</button>
          </div>
        </div>

        <div className={`stage ${labels && !still ? 'stage-open' : ''}`} aria-hidden="true">
          {still ? <img src="/hero/burger-still.webp" alt="" className="film" /> : (
            <video ref={film} className="film" poster="/hero/burger-poster.webp" autoPlay muted loop playsInline
              disablePictureInPicture onTimeUpdate={followFilm} onClick={takeApart}>
              <source src="/hero/burger.webm" type="video/webm" />
              <source src="/hero/burger.mp4" type="video/mp4" />
            </video>
          )}
          {LAYERS.map(({ name, y, side }, index) => (
            <span key={name} className={`layer layer-${side}`} style={{ top: `${y}%`, '--order': index }}>{name}</span>
          ))}
        </div>
      </div>
    </section>
  );
};

export default HeroStage;
