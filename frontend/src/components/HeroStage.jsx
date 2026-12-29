import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AnimatePresence, motion, useMotionValue, useReducedMotion, useSpring, useTransform } from 'motion/react';
import Photo from './Photo';
import { useCart } from '../context/CartContext';
import { money } from '../lib/order';
import './HeroStage.css';

const CHANGE_MS = 5000;
const large = (src) => (src || '').replace(/\/preview$/, '');

/** Small drawings that fly out when the dish changes: leaf, tomato, chilli, onion, carrot. */
const BITS = [
  <path key="leaf" d="M4 28C2 12 14 3 30 3c1 16-8 28-22 27M6 30 20 14" fill="#7cc46a" stroke="#2f6b2a" strokeWidth="2" />,
  <g key="tomato"><circle cx="17" cy="17" r="14" fill="#ff5a3c" stroke="#fff" strokeWidth="3" /><path d="M17 8v18M8 17h18" stroke="#ffd2c4" strokeWidth="3" strokeLinecap="round" /></g>,
  <path key="chilli" d="M5 6c3 14 11 22 25 23-3-3-3-6-6-11S14 7 5 6Zm0 0L2 2" fill="#e01f2d" stroke="#7a0b14" strokeWidth="2" strokeLinecap="round" />,
  <g key="onion" fill="none" stroke="#a8488a" strokeWidth="4"><circle cx="17" cy="17" r="13" /><circle cx="17" cy="17" r="5" /></g>,
  <g key="carrot"><circle cx="17" cy="17" r="14" fill="#f0701a" /><circle cx="17" cy="17" r="8" fill="#ff9a4d" /></g>,
];

// They settle around the rim of the plate, like garnish.
const FLIGHTS = Array.from({ length: 11 }, (_, i) => {
  const angle = (i / 11) * Math.PI * 2 + 0.35;
  const far = 51 + (i % 3) * 5; // percent of the plate's width
  return { x: `${Math.cos(angle) * far}cqw`, y: `${Math.sin(angle) * far}cqw`, turn: 120 + i * 53, size: 40 + (i % 3) * 16 };
});

/** One dish at a time on a giant rolling plate, with everything needed to order it. */
const HeroStage = ({ picks, onBrowse }) => {
  const still = useReducedMotion();
  const cart = useCart();
  const [active, setActive] = useState(0);
  const [chosen, setChosen] = useState(false); // stops the show once somebody picks a dish
  const [paused, setPaused] = useState(false);
  const x = useMotionValue(0);
  const y = useMotionValue(0);
  const moveX = useSpring(useTransform(x, (v) => v * 40), { stiffness: 90, damping: 16 });
  const moveY = useSpring(useTransform(y, (v) => v * 40), { stiffness: 90, damping: 16 });

  useEffect(() => {
    if (still || paused || chosen || picks.length < 2) return undefined;
    const timer = setTimeout(() => setActive((active + 1) % picks.length), CHANGE_MS);
    return () => clearTimeout(timer);
  }, [active, paused, chosen, still, picks.length]);

  useEffect(() => {
    if (still) return undefined;
    const move = (e) => { x.set(e.clientX / window.innerWidth - 0.5); y.set(e.clientY / window.innerHeight - 0.5); };
    window.addEventListener('pointermove', move);
    return () => window.removeEventListener('pointermove', move);
  }, [still, x, y]);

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
              <div className="hero-choices" role="group" aria-label="Dishes">
                {picks.map((p, index) => (
                  <button key={p.dish.id} aria-label={`Show ${p.dish.name}`} aria-pressed={index === active}
                    onClick={() => { setActive(index); setChosen(true); }}>
                    <Photo src={p.dish.image} name={p.dish.name} className="hero-choice" />
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
        {pick && (
          <motion.div className="plate" style={{ x: moveX, y: moveY }} aria-hidden="true">
            <AnimatePresence initial={!still}>
              <motion.div key={pick.dish.id} className="plate-turn"
                initial={{ x: '95%', rotate: 220, scale: 0.7 }} animate={{ x: 0, rotate: 0, scale: 1 }}
                exit={{ y: '115%', rotate: -120, scale: 0.8 }}
                transition={{ type: 'spring', stiffness: 62, damping: 13 }}>
                <Photo src={large(pick.dish.image)} fallback={pick.dish.image} name={pick.dish.name} className="plate-photo" />
              </motion.div>
            </AnimatePresence>
            {!still && (
              <div className="burst" key={pick.dish.id}>
                {FLIGHTS.map((flight, i) => (
                  <motion.svg key={i} viewBox="0 0 34 34" width={flight.size} height={flight.size}
                    initial={{ x: 0, y: 0, scale: 0, rotate: 0 }}
                    animate={{ x: flight.x, y: flight.y, scale: 1, rotate: flight.turn }}
                    transition={{ delay: 0.3 + (i % 5) * 0.03, type: 'spring', stiffness: 46, damping: 11 }}>
                    {BITS[i % BITS.length]}
                  </motion.svg>
                ))}
              </div>
            )}
          </motion.div>
        )}
      </div>
    </section>
  );
};

export default HeroStage;
