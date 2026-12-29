import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AnimatePresence, motion, useReducedMotion } from 'motion/react';
import Photo from './Photo';
import { Scooter } from './Logo';
import { useCart } from '../context/CartContext';
import { money } from '../lib/order';
import './HeroStage.css';

const STAY_MS = 3200;
const RADIUS = 29.5; // where the dishes wait, in percent of the round
const large = (src) => (src || '').replace(/\/preview$/, '');

/** Where a dish waits beside the road, as an offset from the middle. */
const stopAt = (index, count) => {
  const angle = (index / count) * Math.PI * 2;
  return { x: `${(Math.sin(angle) * RADIUS).toFixed(2)}cqw`, y: `${(-Math.cos(angle) * RADIUS).toFixed(2)}cqw` };
};

/** The scooter rides round the block. The dish it stops at is served in the middle. */
const HeroStage = ({ picks, onBrowse }) => {
  const still = useReducedMotion();
  const cart = useCart();
  const count = picks.length;
  const [stop, setStop] = useState(0);        // the stop the scooter rides to; keeps counting up
  const [served, setServed] = useState(null); // the stop it has reached
  const [ride, setRide] = useState(1.4);      // seconds
  const [chosen, setChosen] = useState(false); // the round ends once somebody picks a dish
  const [paused, setPaused] = useState(false);

  useEffect(() => {
    if (still || paused || chosen || count < 2 || served !== stop) return undefined;
    const timer = setTimeout(() => { setRide(1.4); setStop(stop + 1); }, STAY_MS);
    return () => clearTimeout(timer);
  }, [stop, served, paused, chosen, still, count]);

  const goTo = (index) => {
    const steps = (index - (stop % count) + count) % count;
    setChosen(true);
    setRide(0.8 + steps * 0.35);
    setStop(stop + steps);
  };

  const shown = still ? stop : served;
  const active = shown === null ? 0 : shown % count;
  const pick = picks[active];

  return (
    <section className="hero bleed">
      <div className="hero-inner">
        <div className="hero-copy">
          <h1>Hungry? It's already on the way.</h1>
          {pick && (
            <div onPointerEnter={() => setPaused(true)} onPointerLeave={() => setPaused(false)}
              onFocus={() => setPaused(true)} onBlur={() => setPaused(false)}>
              <p className="hero-dish">
                <Link to={`/restaurant/${pick.restaurant.id}`}>{pick.dish.name}</Link>
                <span>{pick.restaurant.name}, {pick.restaurant.deliveryTime}</span>
              </p>
              <div className="hero-actions">
                <button className="hero-add" onClick={() => { cart.add(pick.restaurant, pick.dish); setChosen(true); }}>
                  Add for {money(pick.dish.price)}
                </button>
                <button className="hero-browse" onClick={onBrowse}>See all restaurants</button>
              </div>
            </div>
          )}
        </div>

        <div className="round">
          <svg className="road" viewBox="0 0 100 100" aria-hidden="true">
            <circle cx="50" cy="50" r="40.5" className="road-bed" />
            <circle cx="50" cy="50" r="40.5" className="road-line" />
          </svg>

          {picks.map((p, index) => (
            <button key={p.dish.id} className={`stop ${shown !== null && index === active ? 'stop-served' : ''}`}
              style={{ '--x': stopAt(index, count).x, '--y': stopAt(index, count).y }}
              aria-label={`Show ${p.dish.name}`} aria-pressed={index === active} onClick={() => goTo(index)}>
              <Photo src={p.dish.image} name={p.dish.name} className="stop-photo" />
            </button>
          ))}

          <div className="centre-plate" aria-hidden="true">
            <AnimatePresence>
              {pick && shown !== null && (
                <motion.div key={shown} className="served"
                  initial={still ? false : { ...stopAt(active, count), scale: 0.28, rotate: -40 }}
                  animate={{ x: '0cqw', y: '0cqw', scale: 1, rotate: 0, zIndex: 2 }}
                  exit={{ ...stopAt(active, count), scale: 0.28, rotate: 40, zIndex: 1, transition: { duration: 0.5, ease: [0.5, 0, 0.2, 1] } }}
                  transition={{ type: 'spring', stiffness: 150, damping: 15, mass: 0.9 }}>
                  <Photo src={large(pick.dish.image)} fallback={pick.dish.image} name={pick.dish.name} className="served-photo" />
                </motion.div>
              )}
            </AnimatePresence>
          </div>

          {count > 0 && (
            <motion.div className={`rider ${served === stop ? '' : 'riding'}`} aria-hidden="true"
              initial={{ rotate: still ? 0 : -75 }} animate={{ rotate: (stop / count) * 360 }}
              transition={still ? { duration: 0 } : { duration: ride, ease: [0.45, 0.05, 0.25, 1] }}
              onAnimationComplete={() => setServed(stop)}>
              <Scooter className="rider-scooter" />
            </motion.div>
          )}
        </div>
      </div>
    </section>
  );
};

export default HeroStage;
