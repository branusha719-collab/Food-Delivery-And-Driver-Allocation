import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { motion } from 'motion/react';
import { ArrowDown, Clock, ForkKnife, Star, WarningCircle } from '@phosphor-icons/react';
import { cn } from "@/lib/utils";
import Photo from '../components/Photo';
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

/** Plates from tonight's real menus, floating beside the headline. */
const Hero = ({ dishes, onStart }) => (
  <section className="hero">
    <motion.div className="hero-copy" initial={{ opacity: 0, y: 24 }} animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.6, ease: EASE }}>
      <h1>Hungry?<br />It's already<br />on the way.</h1>
      <p>Order from kitchens near you and follow every step, from the stove to your door.</p>
      <button className="hero-button" onClick={onStart}>
        Browse restaurants <ArrowDown size={18} weight="bold" />
      </button>
    </motion.div>
    <div className="hero-plates" aria-hidden="true">
      {dishes.map((src, index) => (
        <motion.div key={src} className={`plate plate-${index + 1}`}
          initial={{ opacity: 0, scale: 0.5, rotate: -60 }} animate={{ opacity: 1, scale: 1, rotate: 0 }}
          transition={{ delay: 0.15 + index * 0.12, duration: 0.9, ease: EASE }}>
          {/* The menu lists small previews. The same address without /preview is full size. */}
          <Photo src={src.replace(/\/preview$/, '')} fallback={src} name=" " className="plate-photo" />
        </motion.div>
      ))}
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
  const heroDishes = cuisines.slice(0, 5).map((name) => dishOf(all.find((r) => r.cuisine === name))).filter(Boolean);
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
      {!query && <Hero dishes={heroDishes} onStart={() => listRef.current.scrollIntoView({ behavior: scrollStyle() })} />}

      {cuisines.length > 1 && (
        <section className="cuisines" aria-label="Cuisines">
          {['', ...cuisines].map((name, index) => (
            <motion.button key={name} aria-pressed={cuisine === name}
              className={cn("cuisine", cuisine === name && "active")}
              onClick={() => setCuisine(name)}
              initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.05 * index, duration: 0.35, ease: EASE }}>
              <span className="cuisine-plate">
                {name ? <Photo src={dishOf(all.find((r) => r.cuisine === name))} name={name} className="cuisine-photo" />
                  : <ForkKnife size={30} weight="fill" />}
              </span>
              {name || 'All'}
            </motion.button>
          ))}
        </section>
      )}

      {filters.length > 0 && (
        <section className="filters-section" aria-label="Filters">
          <div className="filter-pills">
            {filters.map((filter) => (
              <button key={filter.id} aria-pressed={activeFilters.includes(filter.id)}
                className={cn("filter-pill", activeFilters.includes(filter.id) && "active-filter")}
                onClick={() => toggleFilter(filter.id)}>
                {filter.label}
              </button>
            ))}
          </div>
        </section>
      )}

      <section className="restaurants-section" ref={listRef}>
        {query ? <h1 className="section-title">Results for “{params.get('q').trim()}”</h1>
          : <h2 className="section-title">Restaurants</h2>}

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
                <div className="card-badges">
                  {restaurant.offer && <span className="discount-badge">{restaurant.offer}</span>}
                  {restaurant.deliveryTime && (
                    <span className="time-badge"><Clock size={14} /> {restaurant.deliveryTime}, {restaurant.distance}</span>
                  )}
                </div>
              </div>
              <div className="card-content">
                <div className="card-header">
                  <h3 className="restaurant-name">{restaurant.name}</h3>
                  {restaurant.rating && (
                    <div className="rating-badge"><Star size={14} weight="fill" /> {restaurant.rating}</div>
                  )}
                </div>
                <div className="restaurant-meta">{restaurant.description}</div>
                <div className="featured-dish">
                  {restaurant.address || restaurant.menu.slice(0, 2).map((item) => item.name).join(', ')}
                </div>
              </div>
            </Link>
            </motion.div>
          ))}
        </div>
      </section>
    </div>
  );
};

export default Home;
