import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AnimatePresence, motion, useMotionValue, useReducedMotion, useSpring, useTransform } from 'motion/react';
import { ArrowRight } from '@phosphor-icons/react';
import Photo from './Photo';
import { money } from '../lib/order';
import './HeroStage.css';

const CHANGE_MS = 4200;
const large = (src) => (src || '').replace(/\/preview$/, '');

/** Small drawings that fly out when the dish changes: leaf, tomato, chilli, onion, cheese. */
const BITS = [
  <path key="leaf" d="M4 28C2 12 14 3 30 3c1 16-8 28-22 27M6 30 20 14" fill="#7cc46a" stroke="#2f6b2a" strokeWidth="2" />,
  <g key="tomato"><circle cx="17" cy="17" r="14" fill="#ff5a3c" stroke="#fff" strokeWidth="3" /><path d="M17 8v18M8 17h18" stroke="#ffd2c4" strokeWidth="3" strokeLinecap="round" /></g>,
  <path key="chilli" d="M5 6c3 14 11 22 25 23-3-3-3-6-6-11S14 7 5 6Zm0 0L2 2" fill="#e01f2d" stroke="#7a0b14" strokeWidth="2" strokeLinecap="round" />,
  <g key="onion" fill="none" stroke="#f3d9ff" strokeWidth="4"><circle cx="17" cy="17" r="13" /><circle cx="17" cy="17" r="5" /></g>,
  <path key="cheese" d="M3 24 30 8v18H3Z" fill="#ffc83d" stroke="#b97800" strokeWidth="2" strokeLinejoin="round" />,
];

const FLIGHTS = Array.from({ length: 15 }, (_, i) => {
  const angle = (i / 15) * Math.PI * 2 + (i % 3) * 0.2;
  const far = 48 + (i % 4) * 9; // percent of the stage
  return { x: `${Math.cos(angle) * far}cqw`, y: `${Math.sin(angle) * far}cqw`, turn: 200 + i * 47, size: 26 + (i % 3) * 13 };
});

/** One dish at a time on a rolling plate, the others in orbit around it. */
const HeroStage = ({ picks, active, onChange }) => {
  const still = useReducedMotion();
  const [paused, setPaused] = useState(false);
  const x = useMotionValue(0);
  const y = useMotionValue(0);
  const nearX = useSpring(useTransform(x, (v) => v * 34), { stiffness: 90, damping: 16 });
  const nearY = useSpring(useTransform(y, (v) => v * 34), { stiffness: 90, damping: 16 });
  const farX = useSpring(useTransform(x, (v) => v * -20), { stiffness: 60, damping: 16 });
  const farY = useSpring(useTransform(y, (v) => v * -20), { stiffness: 60, damping: 16 });

  useEffect(() => {
    if (still || paused || picks.length < 2) return undefined;
    const timer = setTimeout(() => onChange((active + 1) % picks.length), CHANGE_MS);
    return () => clearTimeout(timer);
  }, [active, paused, still, picks.length, onChange]);

  // The whole window moves the plates, not only the area over them.
  useEffect(() => {
    if (still) return undefined;
    const move = (e) => { x.set(e.clientX / window.innerWidth - 0.5); y.set(e.clientY / window.innerHeight - 0.5); };
    window.addEventListener('pointermove', move);
    return () => window.removeEventListener('pointermove', move);
  }, [still, x, y]);

  if (!picks.length) return <div className="stage" />;
  const { dish, restaurant } = picks[active];

  return (
    <div className={`stage ${paused || still ? 'stage-paused' : ''}`}
      onPointerEnter={(e) => e.pointerType === 'mouse' && setPaused(true)} onPointerLeave={() => setPaused(false)}
      onFocus={() => setPaused(true)} onBlur={() => setPaused(false)}>
      <motion.div className="orbit-layer" style={{ x: farX, y: farY }}>
        <div className="orbit">
          {picks.map((pick, index) => (
            <span key={pick.dish.id} className="orbit-seat" style={{ '--seat': `${(index / picks.length) * 360}deg` }}>
              <button className={index === active ? 'orbit-dish on' : 'orbit-dish'} aria-label={`Show ${pick.dish.name}`}
                aria-pressed={index === active} onClick={() => onChange(index)}>
                <Photo src={pick.dish.image} name={pick.dish.name} className="orbit-photo" />
              </button>
            </span>
          ))}
        </div>
      </motion.div>

      <motion.div className="star" style={{ x: nearX, y: nearY }}>
        {!still && (
          <div className="burst" key={dish.id} aria-hidden="true">
            {FLIGHTS.map((flight, i) => (
              <motion.svg key={i} viewBox="0 0 34 34" width={flight.size} height={flight.size}
                initial={{ x: 0, y: 0, scale: 0, rotate: 0, opacity: 1 }}
                animate={{ x: flight.x, y: flight.y, scale: [0, 1.25, 1], rotate: flight.turn, opacity: [1, 1, 0] }}
                transition={{ duration: 2.1, delay: 0.22 + (i % 5) * 0.03, ease: [0.16, 0.9, 0.3, 1], opacity: { duration: 2.1, delay: 0.25, times: [0, 0.65, 1] } }}>
                {BITS[i % BITS.length]}
              </motion.svg>
            ))}
          </div>
        )}
        <AnimatePresence initial={!still}>
          <motion.div key={dish.id} className="star-plate"
            initial={{ x: '130%', rotate: 300, scale: 0.55, opacity: 0 }}
            animate={{ x: 0, rotate: 0, scale: 1, opacity: 1 }}
            exit={{ x: '-120%', rotate: -260, scale: 0.4, opacity: 0 }}
            transition={{ type: 'spring', stiffness: 74, damping: 13, mass: 0.9 }}>
            <Photo src={large(dish.image)} fallback={dish.image} name={dish.name} className="star-photo" />
          </motion.div>
        </AnimatePresence>
        <AnimatePresence mode="wait">
          <motion.div key={dish.id} className="star-tag"
            initial={{ scale: 0, rotate: -18 }} animate={{ scale: 1, rotate: -4 }} exit={{ scale: 0, rotate: 12 }}
            transition={{ type: 'spring', stiffness: 380, damping: 17, delay: 0.12 }}>
            <Link to={`/restaurant/${restaurant.id}`}>
              <span>{dish.name}</span>
              <strong>{money(dish.price)} <ArrowRight size={18} weight="bold" /></strong>
            </Link>
          </motion.div>
        </AnimatePresence>
      </motion.div>
    </div>
  );
};

export default HeroStage;
