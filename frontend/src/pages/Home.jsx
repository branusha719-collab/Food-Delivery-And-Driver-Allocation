import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  Bell, CookingPot, ForkKnife, HouseLine, Moped, Plus, Star, WarningCircle
} from '@phosphor-icons/react';
import { cn } from "@/lib/utils";
import HeroStage from '../components/HeroStage';
import Photo from '../components/Photo';
import { useCart } from '../context/CartContext';
import { money } from '../lib/order';
import { getRestaurants } from '../services/api';
import './Home.css';

const scrollStyle = () => (window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth');

const maxMinutes = (r) => parseInt(r.deliveryTime.split('-')[1], 10);

const FILTERS = [
  { id: 'top_rated', label: 'Rated 4.5 and up', has: (r) => r.rating, test: (r) => r.rating >= 4.5 },
  { id: 'fast_delivery', label: 'Under 30 minutes', has: (r) => r.deliveryTime, test: (r) => maxMinutes(r) <= 30 }
];

const dishOf = (restaurant) => restaurant?.menu.find((item) => item.image)?.image;

// The menu lists small previews. The same address without /preview is full size.
const large = (src) => (src || '').replace(/\/preview$/, '');

/** The first dish with a photo from each of the best rated restaurants. */
const picksFrom = (restaurants) => [...restaurants]
  .sort((a, b) => b.rating - a.rating)
  .map((restaurant) => ({ restaurant, dish: restaurant.menu.find((item) => item.image && item.available) }))
  .filter((pick, index, all) => pick.dish && all.findIndex((p) => p.dish?.name === pick.dish.name) === index)
  .slice(0, 8);

const Picks = ({ picks }) => {
  const cart = useCart();
  return (
    <section className="picks bleed" aria-labelledby="picks-title">
      <h2 id="picks-title">Tonight's picks</h2>
      <div className="picks-row">
        {picks.map(({ restaurant, dish }) => {
          const quantity = cart.restaurant?.id === restaurant.id ? cart.quantityOf(dish.id) : 0;
          return (
            <article key={restaurant.id} className="pick">
              <Link to={`/restaurant/${restaurant.id}`}>
                <Photo src={large(dish.image)} fallback={dish.image} name={dish.name} className="pick-photo" />
                <h3>{dish.name}</h3>
                <span>{restaurant.name}</span>
              </Link>
              <button aria-label={`Add ${dish.name}, ${money(dish.price)}`} onClick={() => cart.add(restaurant, dish)}>
                <strong>{money(dish.price)}</strong> {quantity ? `${quantity} in cart` : <Plus size={18} weight="bold" />}
              </button>
            </article>
          );
        })}
      </div>
    </section>
  );
};

/** Three dishes tell more about a kitchen than a picture of its tables. */
const RestaurantCard = ({ restaurant }) => (
  <Link to={`/restaurant/${restaurant.id}`} className="restaurant-card">
    <div className="card-photos">
      {[0, 1, 2].map((n) => {
        const item = restaurant.menu.filter((dish) => dish.image)[n];
        return <Photo key={n} src={n ? item?.image : large(item?.image)} fallback={item?.image || restaurant.image}
          name={restaurant.name} className={`card-photo card-photo-${n}`} />;
      })}
    </div>
    <div className="card-line">
      <h3 className="restaurant-name">{restaurant.name}</h3>
      {restaurant.rating && <span className="rating-badge"><Star size={15} weight="fill" /> {restaurant.rating}</span>}
    </div>
    <p>{[restaurant.cuisine, restaurant.deliveryTime, restaurant.distance].filter(Boolean).join(', ')}</p>
  </Link>
);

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
        {JOURNEY.map(({ icon: Icon, title, text }) => (
          <li key={title}>
            <span className="journey-icon"><Icon size={30} weight="fill" /></span>
            <h3>{title}</h3>
            <p>{text}</p>
          </li>
        ))}
      </ol>
      <button className="journey-button" onClick={onStart}>Choose a restaurant</button>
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
      {!query && <HeroStage picks={picks.slice(0, 6)} onBrowse={showList} />}

      {cuisines.length > 1 && (
        <section className="cuisines" aria-label="Cuisines">
          {['', ...cuisines].map((name) => {
            const count = name ? all.filter((r) => r.cuisine === name).length : all.length;
            const photo = dishOf(all.find((r) => r.cuisine === name));
            return (
              <button key={name} aria-pressed={cuisine === name} className={cn("cuisine", cuisine === name && "active")}
                onClick={() => { setCuisine(name); if (!query) showList(); }}>
                <span className="cuisine-label"><strong>{name || 'All'}</strong>{count} {count === 1 ? 'place' : 'places'}</span>
                {name ? <Photo src={large(photo)} fallback={photo} name={name} className="cuisine-photo" />
                  : <span className="cuisine-photo cuisine-all"><ForkKnife size={44} weight="fill" /></span>}
              </button>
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
                <div className="skeleton card-photos" />
                <div className="skeleton line" /><div className="skeleton line short" />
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
          {matches.map((restaurant) => (
            <RestaurantCard key={restaurant.id} restaurant={restaurant} />
          ))}
        </div>
      </section>

      {!query && all.length > 0 && <Journey onStart={showList} />}
    </div>
  );
};

export default Home;
