import React, { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { AnimatePresence, motion, useReducedMotion } from 'motion/react';
import Photo from './Photo';
import { useCart } from '../context/CartContext';
import { money } from '../lib/order';
import './HeroStage.css';

/** Dishes with a good photo from above, and what goes into them (from their recipes). */
const RECIPES = {
  53368: ['prawn', 'red-pepper', 'carrots', 'egg', 'garlic', 'onion'],                  // Singapore noodles
  53550: ['strawberries', 'mint', 'egg', 'strawberries', 'mint', 'strawberries'],       // Strawberry tart
  53358: ['coriander', 'green-chilli', 'onion', 'garlic', 'lemon', 'coriander'],         // Chicken mandi
  53182: ['yellow-pepper', 'lemon', 'red-pepper', 'parsley', 'garlic', 'onion'],        // Seafood rice
  53498: ['lime', 'basil', 'red-pepper', 'ginger', 'onion', 'garlic'],                  // Red curry
};

// Where each ingredient floats around the plate (percent of the stage), its size and its tilt.
const SPOTS = [
  { x: -39, y: -27, size: 27, tilt: -14 },
  { x: 36, y: -33, size: 25, tilt: 12 },
  { x: 43, y: 8, size: 22, tilt: -10 },
  { x: 27, y: 38, size: 25, tilt: 16 },
  { x: -23, y: 40, size: 22, tilt: -18 },
  { x: -44, y: 13, size: 21, tilt: 10 },
];

const GATHER_MS = 1900;  // the ingredients float in and wait
const COOK_MS = 1150;    // they drop on the plate one after another
const SERVE_MS = 4200;   // the finished dish stays
const DROP_GAP = 0.11;   // seconds between two drops

const photoOf = (dish) => `/dishes/${dish.id}.webp`; // our own copy, so it is there in time
const at = (spot, far = 1) => ({ x: `${spot.x * far}cqw`, y: `${spot.y * far}cqw` });

/** Dishes from the open menus that we have a recipe for. */
const dishesFrom = (restaurants) => Object.keys(RECIPES).flatMap((id) => {
  for (const restaurant of restaurants) {
    const dish = restaurant.menu.find((item) => String(item.id) === id && item.available);
    if (dish) return [{ restaurant, dish, ingredients: RECIPES[id] }];
  }
  return [];
});

const ingredient = {
  away: (spot) => ({ ...at(spot, 2.3), scale: 1.5, rotate: spot.tilt * 9, opacity: 0 }),
  gather: ({ index, ...spot }) => ({
    ...at(spot), scale: 1, rotate: spot.tilt, opacity: 1,
    transition: { type: 'spring', stiffness: 62, damping: 12, delay: index * 0.09, opacity: { duration: 0.2, delay: index * 0.09 } },
  }),
  cook: ({ index, ...spot }) => ({
    x: [null, `${spot.x * 0.8}cqw`, '0cqw'], y: [null, `${spot.y * 0.8 - 13}cqw`, '0cqw'],
    scale: [null, 1.12, 0.2], rotate: spot.tilt + 200, opacity: [1, 1, 0],
    transition: { duration: 0.55, delay: index * DROP_GAP, times: [0, 0.42, 1], ease: ['easeOut', 'easeIn'], opacity: { duration: 0.55, delay: index * DROP_GAP, times: [0, 0.9, 1] } },
  }),
};

/** Ingredients fly in, drop on the plate and become the finished dish. */
const HeroStage = ({ restaurants, onBrowse }) => {
  const still = useReducedMotion();
  const cart = useCart();
  const dishes = useMemo(() => dishesFrom(restaurants), [restaurants]);
  const [turn, setTurn] = useState(0);
  const [phase, setPhase] = useState('gather'); // gather, cook, serve
  const [loaded, setLoaded] = useState([]);     // dishes whose photo is ready
  const [hold, setHold] = useState(false);      // the pointer or keyboard is on the buttons
  const step = still ? 'serve' : phase;
  const count = dishes.length;
  const pick = dishes[turn % count];
  const ready = loaded.includes(pick?.dish.id);

  useEffect(() => {
    if (still || !count) return undefined;
    if (phase === 'serve' && (hold || count < 2)) return undefined;
    if (phase === 'gather' && !ready) return undefined; // never cook without the photo
    const [wait, next] = { gather: [GATHER_MS, 'cook'], cook: [COOK_MS, 'serve'], serve: [SERVE_MS, 'gather'] }[phase];
    const timer = setTimeout(() => {
      if (phase === 'serve') setTurn((n) => n + 1);
      setPhase(next);
    }, wait);
    return () => clearTimeout(timer);
  }, [phase, turn, hold, still, count, ready]);

  // Load this photo and the next one early, so that they are there when the ingredients land.
  useEffect(() => {
    if (!count) return;
    [turn, turn + 1].map((n) => dishes[n % count].dish).forEach((dish) => {
      const photo = new Image();
      photo.onload = photo.onerror = () => setLoaded((ids) => (ids.includes(dish.id) ? ids : [...ids, dish.id]));
      photo.src = photoOf(dish);
    });
  }, [turn, dishes, count]);

  return (
    <section className="hero bleed">
      <div className="hero-inner">
        <div className="hero-copy">
          <h1>Hungry? It's already on the way.</h1>
          {pick && (
            <div onPointerEnter={() => setHold(true)} onPointerLeave={() => setHold(false)}
              onFocus={() => setHold(true)} onBlur={() => setHold(false)}>
              <p className="hero-dish">
                <Link to={`/restaurant/${pick.restaurant.id}`}>{pick.dish.name}</Link>
                <span>{pick.restaurant.name}, {pick.restaurant.deliveryTime}</span>
              </p>
              <div className="hero-actions">
                <button className="hero-add" onClick={() => cart.add(pick.restaurant, pick.dish)}>
                  Add for {money(pick.dish.price)}
                </button>
                <button className="hero-browse" onClick={onBrowse}>See restaurants</button>
              </div>
            </div>
          )}
        </div>

        {pick && (
          <div className="stage" aria-hidden="true">
            <AnimatePresence>
              <motion.div key={turn} className="stage-plate"
                initial={still ? false : { x: '95cqw', rotate: 160 }} animate={{ x: '0cqw', rotate: 0 }}
                exit={{ x: '-150cqw', rotate: -200, transition: { duration: 0.75, ease: [0.6, 0, 0.9, 0.5] } }}
                transition={{ type: 'spring', stiffness: 70, damping: 15 }}>
                <motion.div className="plate"
                  animate={step === 'cook' ? { scale: [1, 0.965, 1.01, 0.97, 1.015, 0.975, 1] } : { scale: step === 'serve' ? 1.2 : 1 }}
                  transition={still ? { duration: 0 } : step === 'cook' ? { duration: 0.75, delay: 0.45 } : { type: 'spring', stiffness: 130, damping: 11 }}>
                  <motion.div className="plate-food" initial={false}
                    animate={step === 'gather' ? { clipPath: 'circle(0% at 50% 50%)', rotate: -50, scale: 0.8 }
                      : { clipPath: 'circle(51% at 50% 50%)', rotate: 0, scale: 1 }}
                    transition={still ? { duration: 0 } : { duration: 0.8, delay: 0.45, ease: [0.22, 1, 0.36, 1] }}>
                    <Photo src={photoOf(pick.dish)} fallback={pick.dish.image} name={pick.dish.name} className="plate-photo" />
                  </motion.div>
                </motion.div>
              </motion.div>
            </AnimatePresence>

            {!still && pick.ingredients.map((name, index) => (
              <motion.img key={`${turn}-${index}`} src={`/ingredients/${name}.webp`} alt="" className="ingredient"
                style={{ width: `${SPOTS[index].size}cqw`, height: `${SPOTS[index].size}cqw`, marginLeft: `${-SPOTS[index].size / 2}cqw`, marginTop: `${-SPOTS[index].size / 2}cqw` }}
                custom={{ ...SPOTS[index], index }} variants={ingredient}
                initial="away" animate={step === 'gather' ? 'gather' : 'cook'} />
            ))}
          </div>
        )}
      </div>
    </section>
  );
};

export default HeroStage;
