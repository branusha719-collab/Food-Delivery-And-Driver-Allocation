import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { motion } from 'motion/react';
import {
  ArrowRight, Bell, Clock, CookingPot, ForkKnife, HouseLine, MagnifyingGlass, Moped, Plus, Star, WarningCircle
} from '@phosphor-icons/react';
import { cn } from "@/lib/utils";
import HeroStage from '../components/HeroStage';
import Photo from '../components/Photo';
import { useCart } from '../context/CartContext';
import { AREAS } from '../lib/areas';
import { money } from '../lib/order';
import { getRestaurants } from '../services/api';
import './Home.css';

const scrollStyle = () => (window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth');

const maxMinutes = (r) => parseInt(r.deliveryTime.split('-')[1], 10);

const FILTERS = [
  { id: 'top_rated', label: 'Rated 4.5 and up', has: (r) => r.rating, test: (r) => r.rating >= 4.5 },
  { id: 'fast_delivery', label: 'Under 30 minutes', has: (r) => r.deliveryTime, test: (r) => maxMinutes(r) <= 30 }
];

const EASE = [0.22, 1, 0.36, 1];
const dishOf = (restaurant) => restaurant?.menu.find((item) => item.image)?.image;

// The menu lists small previews. The same address without /preview is full size.
const large = (src) => (src || '').replace(/\/preview$/, '');

/** The first dish with a photo from each of the best rated restaurants. */
const picksFrom = (restaurants) => [...restaurants]
  .sort((a, b) => b.rating - a.rating)
  .map((restaurant) => ({ restaurant, dish: restaurant.menu.find((item) => item.image && item.available) }))
  .filter((pick, index, all) => pick.dish && all.findIndex((p) => p.dish?.name === pick.dish.name) === index)
  .slice(0, 8);

/** The headline and search, beside dishes from the real menus. */
// The background follows the dish. White text is readable on all of them.
const HERO_COLORS = ['#c93d0a', '#1f6b45', '#a3213a', '#0f5f6b', '#8a4708', '#5b2a86'];

const Hero = ({ picks, restaurants, onStart, onSearch }) => {
  const [text, setText] = useState('');
  const [active, setActive] = useState(0);
  const stagePicks = useMemo(() => picks.slice(0, 6), [picks]);
  const dishCount = restaurants.reduce((sum, r) => sum + r.menu.length, 0);
  return (
    <section className="hero bleed" style={{ backgroundColor: HERO_COLORS[active] }}>
      <div className="hero-inner">
        <motion.div className="hero-copy" initial={{ opacity: 0, y: 24 }} animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.6, ease: EASE }}>
          <h1>
            {['Hungry?', "It's already", 'on the way.'].map((line, index) => (
              <span key={line} className="hero-line">
                <motion.span initial={{ y: '110%', rotate: 6 }} animate={{ y: 0, rotate: 0 }}
                  transition={{ delay: 0.1 + index * 0.13, type: 'spring', stiffness: 130, damping: 15 }}>{line}</motion.span>{' '}
              </span>
            ))}
          </h1>
          <p>Order from kitchens near you and follow every step, from the stove to your door.</p>
          <form className="hero-search" role="search"
            onSubmit={(e) => { e.preventDefault(); if (text.trim()) onSearch(text.trim()); else onStart(); }}>
            <MagnifyingGlass size={22} weight="bold" />
            <input aria-label="What are you craving?" placeholder="What are you craving?" value={text}
              onChange={(e) => setText(e.target.value)} />
            <button>Find food</button>
          </form>
          {restaurants.length > 0 && (
            <ul className="hero-facts">
              <li><strong>{restaurants.length}</strong> restaurants</li>
              <li><strong>{dishCount}</strong> dishes</li>
              <li><strong>{AREAS.length}</strong> areas of Bengaluru</li>
            </ul>
          )}
        </motion.div>
        <HeroStage picks={stagePicks} active={active} onChange={setActive} />
      </div>
      <div className="ticker" aria-hidden="true">
        {[0, 1].map((copy) => (
          <div key={copy} className="ticker-row">
            {restaurants.slice(0, 14).map((r) => r.menu[1] && <span key={r.id}>{r.menu[1].name}</span>)}
          </div>
        ))}
      </div>
    </section>
  );
};

const Picks = ({ picks }) => {
  const cart = useCart();
  return (
    <section className="picks" aria-labelledby="picks-title">
      <h2 id="picks-title" className="section-title">Tonight's picks</h2>
      <p className="section-note">One dish from each of our best rated kitchens.</p>
      <div className="picks-row">
        {picks.map(({ restaurant, dish }, index) => {
          const quantity = cart.restaurant?.id === restaurant.id ? cart.quantityOf(dish.id) : 0;
          return (
            <motion.article key={restaurant.id} className="pick"
              initial={{ opacity: 0, x: 40 }} whileInView={{ opacity: 1, x: 0 }} viewport={{ once: true }}
              transition={{ delay: Math.min(index, 4) * 0.07, duration: 0.5, ease: EASE }}>
              <Link to={`/restaurant/${restaurant.id}`} className="pick-link">
                <Photo src={large(dish.image)} fallback={dish.image} name={dish.name} className="pick-photo" />
                <h3>{dish.name}</h3>
                <span>{restaurant.name}</span>
              </Link>
              <div className="pick-foot">
                <strong>{money(dish.price)}</strong>
                <button aria-label={`Add ${dish.name}`} onClick={() => cart.add(restaurant, dish)}>
                  <Plus size={16} weight="bold" /> {quantity ? `Add (${quantity})` : 'Add'}
                </button>
              </div>
            </motion.article>
          );
        })}
      </div>
    </section>
  );
};

const JOURNEY = [
  { icon: Bell, title: 'The kitchen says yes', text: 'You see it the second your order is accepted.' },
  { icon: CookingPot, title: 'Your food is cooked', text: 'The page moves on by itself. No refreshing.' },
  { icon: Moped, title: 'A driver is matched', text: 'Chosen for distance, workload and time.' },
  { icon: HouseLine, title: 'It reaches your door', text: 'With an arrival estimate from the first minute.' },
];

/** What happens after ordering, with a rider travelling along the road. */
const Journey = ({ onStart }) => (
  <section className="journey bleed">
    <div className="journey-inner">
      <h2>From the stove<br />to your street.</h2>
      <div className="journey-road" aria-hidden="true"><span className="journey-rider"><Moped size={30} weight="fill" /></span></div>
      <ol>
        {JOURNEY.map(({ icon: Icon, title, text }, index) => (
          <motion.li key={title} initial={{ opacity: 0, y: 30 }} whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true }} transition={{ delay: index * 0.12, duration: 0.5, ease: EASE }}>
            <span className="journey-icon"><Icon size={30} weight="fill" /></span>
            <h3>{title}</h3>
            <p>{text}</p>
          </motion.li>
        ))}
      </ol>
      <button className="hero-button" onClick={onStart}>Choose a restaurant <ArrowRight size={18} weight="bold" /></button>
    </div>
  </section>
);

const Home = () => {
  const [params, setParams] = useSearchParams();
  const query = (params.get('q') || '').trim().toLowerCase();
  const [cuisine, setCuisine] = useState('');
  const [activeFilters, setActiveFilters] = useState([]);
  const [restaurants, setRestaurants] = useState(null);
  const [error, setError] = useState('');
  const listRef = useRef(null);

  const load = useCallback(() => {
    setError('');
    getRestaurants().then(setRestaurants).catch((err) => setError(err.message));
  }, []);
  useEffect(load, [load]);

  const all = restaurants || [];
  // Only offer choices that the restaurants on screen can actually match.
  const cuisines = useMemo(
    () => [...new Set((restaurants || []).map((r) => r.cuisine).filter(Boolean))].sort(),
    [restaurants]
  );
  const picks = useMemo(() => picksFrom(restaurants || []), [restaurants]);
  const showList = () => listRef.current.scrollIntoView({ behavior: scrollStyle() });
  const filters = FILTERS.filter((f) => all.some(f.has));

  const matches = all.filter((r) => {
    if (query && ![r.name, r.description, ...r.menu.map((i) => i.name)]
      .some((text) => text.toLowerCase().includes(query))) return false;
    if (cuisine && r.cuisine !== cuisine) return false;
    return FILTERS.every((f) => !activeFilters.includes(f.id) || f.test(r));
  });

  const toggleFilter = (id) =>
    setActiveFilters((prev) => (prev.includes(id) ? prev.filter((f) => f !== id) : [...prev, id]));

  const clearAll = () => {
    setCuisine('');
    setActiveFilters([]);
    setParams({}, { replace: true });
  };

  return (
    <div className="home-page">
      {!query && (
        <Hero picks={picks} restaurants={all} onStart={showList}
          onSearch={(text) => { setParams({ q: text }); window.scrollTo(0, 0); }} />
      )}

      {cuisines.length > 1 && (
        <section className="cuisines" aria-label="Cuisines">
          {['', ...cuisines].map((name, index) => {
            const count = name ? all.filter((r) => r.cuisine === name).length : all.length;
            const photo = dishOf(all.find((r) => r.cuisine === name));
            return (
              <motion.button key={name} aria-pressed={cuisine === name}
                className={cn("cuisine", cuisine === name && "active")}
                onClick={() => { setCuisine(name); if (!query) showList(); }}
                initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 0.05 * index, duration: 0.4, ease: EASE }}>
                {name ? <Photo src={large(photo)} fallback={photo} name={name} className="cuisine-photo" />
                  : <ForkKnife className="cuisine-all" size={44} weight="fill" />}
                <span className="cuisine-label"><strong>{name || 'All'}</strong>{count} {count === 1 ? 'place' : 'places'}</span>
              </motion.button>
            );
          })}
        </section>
      )}

      {!query && picks.length > 3 && <Picks picks={picks} />}

      <section className="restaurants-section" ref={listRef}>
        <div className="list-head">
        {query ? <h1 className="section-title">Results for “{params.get('q').trim()}”</h1>
          : <h2 className="section-title">{cuisine ? `${cuisine} restaurants` : 'All restaurants'}</h2>}
          {filters.length > 0 && (
          <div className="filter-pills" role="group" aria-label="Filters">
            {filters.map((filter) => (
              <button key={filter.id} aria-pressed={activeFilters.includes(filter.id)}
                className={cn("filter-pill", activeFilters.includes(filter.id) && "active-filter")}
                onClick={() => toggleFilter(filter.id)}>
                {filter.label}
              </button>
            ))}
          </div>
      )}
        </div>

        {error && (
          <p className="notice notice-error" role="alert">
            <WarningCircle size={20} weight="fill" />
            <span>{error} <button className="link-button" onClick={load}>Try again</button></span>
          </p>
        )}
        {!restaurants && !error && (
          <div className="restaurant-grid" role="status" aria-label="Loading restaurants">
            {Array.from({ length: 8 }, (_, i) => (
              <div key={i} className="restaurant-card">
                <div className="skeleton card-image-wrapper" />
                <div className="card-content"><div className="skeleton line" /><div className="skeleton line short" /></div>
              </div>
            ))}
          </div>
        )}
        {restaurants && matches.length === 0 && (
          <div className="empty-results">
            {all.length === 0 ? <p>No restaurants are open right now. Check back later.</p> : (
              <>
                <p>No restaurants match your search and filters.</p>
                <button className="btn-quiet" onClick={clearAll}>Show all restaurants</button>
              </>
            )}
          </div>
        )}

        <div className="restaurant-grid">
          {matches.map((restaurant, index) => (
            <motion.div key={restaurant.id}
              initial={{ opacity: 0, y: 28 }} whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true, margin: '0px 0px -40px' }}
              transition={{ delay: (index % 4) * 0.06, duration: 0.45, ease: EASE }}>
            <Link to={`/restaurant/${restaurant.id}`} className="restaurant-card card-level-1">
              <div className="card-image-wrapper">
                <Photo src={restaurant.image} fallback={dishOf(restaurant)} name={restaurant.name} className="restaurant-image" />
                <div className="card-shade">
                  <h3 className="restaurant-name">{restaurant.name}</h3>
                  <span>{restaurant.description}</span>
                </div>
                <div className="card-badges">
                  {restaurant.offer && <span className="discount-badge">{restaurant.offer}</span>}
                  {restaurant.deliveryTime && (
                    <span className="time-badge"><Clock size={14} /> {restaurant.deliveryTime}, {restaurant.distance}</span>
                  )}
                </div>
              </div>
              <div className="card-content">
                <div className="card-dishes">
                  {restaurant.menu.slice(0, 3).map((item) => (
                    <Photo key={item.id} src={item.image} name={item.name} className="card-dish" />
                  ))}
                  {restaurant.menu.length > 3 && <span className="card-dish card-more">+{restaurant.menu.length - 3}</span>}
                </div>
                {restaurant.rating && (
                  <div className="rating-badge"><Star size={15} weight="fill" /> {restaurant.rating}</div>
                )}
              </div>
            </Link>
            </motion.div>
          ))}
        </div>
      </section>

      {!query && all.length > 0 && <Journey onStart={showList} />}
    </div>
  );
};

export default Home;
