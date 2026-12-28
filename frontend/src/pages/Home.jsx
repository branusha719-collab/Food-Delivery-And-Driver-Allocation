import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Clock, Star, WarningCircle } from '@phosphor-icons/react';
import { cn } from "@/lib/utils";
import Photo from '../components/Photo';
import { getRestaurants } from '../services/api';
import './Home.css';

const maxMinutes = (r) => parseInt(r.deliveryTime.split('-')[1], 10);

const FILTERS = [
  { id: 'top_rated', label: 'Rated 4.5 and up', has: (r) => r.rating, test: (r) => r.rating >= 4.5 },
  { id: 'fast_delivery', label: 'Under 30 minutes', has: (r) => r.deliveryTime, test: (r) => maxMinutes(r) <= 30 },
  { id: 'free_delivery', label: 'Free delivery', has: (r) => r.offer, test: (r) => r.offer === 'Free Delivery' }
];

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
        <section className="hero-section">
          <div className="hero-content">
            <h1>Culinary Excellence Delivered</h1>
            <p>Experience the city's finest dining, right at your doorstep.</p>
            <button className="btn-primary"
              onClick={() => listRef.current.scrollIntoView({ behavior: 'smooth' })}>
              See restaurants
            </button>
          </div>
        </section>
      )}

      {cuisines.length > 1 && (
        <section className="categories-section" aria-label="Cuisines">
          <div className="categories-scroll">
            {['', ...cuisines].map((name) => (
              <button key={name} aria-pressed={cuisine === name}
                className={cn("category-pill", cuisine === name && "active")}
                onClick={() => setCuisine(name)}>
                {name || 'All cuisines'}
              </button>
            ))}
          </div>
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
        <h2 className="section-title">{query ? `Results for “${params.get('q').trim()}”` : 'Restaurants'}</h2>

        {error && (
          <p className="notice notice-error" role="alert">
            <WarningCircle size={20} weight="fill" />
            <span>{error} <button className="link-button" onClick={load}>Try again</button></span>
          </p>
        )}
        {!restaurants && !error && <p>Loading restaurants…</p>}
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
          {matches.map((restaurant) => (
            <Link to={`/restaurant/${restaurant.id}`} key={restaurant.id} className="restaurant-card card-level-1">
              <div className="card-image-wrapper">
                <Photo src={restaurant.image} name={restaurant.name} className="restaurant-image" />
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
                {restaurant.address && <div className="featured-dish">{restaurant.address}</div>}
              </div>
            </Link>
          ))}
        </div>
      </section>
    </div>
  );
};

export default Home;
