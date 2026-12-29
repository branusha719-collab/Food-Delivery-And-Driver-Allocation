import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  Bell, CaretLeft, CaretRight, CookingPot, ForkKnife, HouseLine, Moped, Plus, Star, WarningCircle
} from '@phosphor-icons/react';
import { cn } from "@/lib/utils";
import HeroStage from '../components/HeroStage';
import { DietFilter, DietMark } from '../components/Diet';
import Photo from '../components/Photo';
import { useCart } from '../context/CartContext';
import { DIETS, dietOf, useDiet } from '../lib/diet';
import { money } from '../lib/order';
import { getRestaurants } from '../services/api';
import './Home.css';

const scrollStyle = () => (window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth');

const maxMinutes = (r) => parseInt(r.deliveryTime.split('-')[1], 10);

const FILTERS = [
  { id: 'top_rated', label: 'Rated 4.5 and up', has: (r) => r.rating, test: (r) => r.rating >= 4.5 },
  { id: 'fast_delivery', label: 'Under 30 minutes', has: (r) => r.deliveryTime, test: (r) => maxMinutes(r) <= 30 }
];

const SHELF_SIZE = 8;  // restaurants in one sliding row
const FIRST_FEW = 6;   // restaurants in the list before "Show all"

/** The photo of dish number `n`, or of the first dish if the menu is shorter. */
const dishOf = (restaurant, n = 0) => {
  const photos = (restaurant?.menu || []).map((item) => item.image).filter(Boolean);
  return photos[n] || photos[0];
};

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
                <h3><DietMark item={dish} /> {dish.name}</h3>
                <span>{restaurant.name}</span>
              </Link>
              <button aria-label={`Add ${dish.name}, ${money(dish.price)}`} onClick={(event) => cart.add(restaurant, dish, event.currentTarget)}>
                <strong>{money(dish.price)}</strong> {quantity ? <span key={quantity} className="count-step">{quantity} in cart</span> : <Plus size={18} weight="bold" />}
              </button>
            </article>
          );
        })}
      </div>
    </section>
  );
};

/** Three dishes tell more about a kitchen than a picture of its tables. */
const RestaurantCard = ({ restaurant, diet }) => (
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
    {(diet || restaurant.pureVeg) && (
      <p className="card-diet"><DietMark id={diet || 'veg'} />
        {diet ? `${restaurant.menu.length} ${DIETS.find((d) => d.id === diet).label.toLowerCase()} ${restaurant.menu.length === 1 ? 'dish' : 'dishes'}` : 'Pure veg'}</p>
    )}
  </Link>
);

/** A short row of restaurants that slides sideways. */
const Shelf = ({ title, restaurants, photoOf }) => {
  const row = useRef(null);
  const id = `shelf-${title.replace(/\W+/g, '-').toLowerCase()}`;
  const slide = (way) => row.current.scrollBy({ left: way * row.current.clientWidth * 0.8, behavior: scrollStyle() });
  return (
    <section className="shelf" aria-labelledby={id}>
      <div className="shelf-head">
        <h2 id={id}>{title}</h2>
        <div className="shelf-arrows">
          <button aria-label={`${title}: back`} onClick={() => slide(-1)}><CaretLeft size={20} weight="bold" /></button>
          <button aria-label={`${title}: forward`} onClick={() => slide(1)}><CaretRight size={20} weight="bold" /></button>
        </div>
      </div>
      <div className="shelf-row" ref={row}>
        {restaurants.map((restaurant) => {
          const photo = dishOf(restaurant, photoOf) || restaurant.image;
          return (
            <Link key={restaurant.id} to={`/restaurant/${restaurant.id}`} className="shelf-card">
              <Photo src={large(photo)} fallback={photo} name={restaurant.name} className="shelf-photo" />
              <h3>{restaurant.name}</h3>
              <p>
                {restaurant.rating && <><Star size={15} weight="fill" /> <strong>{restaurant.rating}</strong> </>}
                {restaurant.deliveryTime}
              </p>
              <p className="shelf-kind">{restaurant.cuisine}</p>
            </Link>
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
  const [diet, setDiet] = useDiet();
  const [activeFilters, setActiveFilters] = useState([]);
  const [restaurants, setRestaurants] = useState(null);
  const [error, setError] = useState('');
  const [showAll, setShowAll] = useState(false);
  const listRef = useRef(null);

  const load = useCallback(() => {
    setError('');
    getRestaurants().then(setRestaurants).catch((err) => setError(err.message));
  }, []);
  useEffect(load, [load]);

  // With a diet chosen, every row below only knows the matching dishes, so photos match too.
  const all = useMemo(() => (restaurants || [])
    .map((r) => (diet ? { ...r, menu: r.menu.filter((item) => dietOf(item) === diet) } : r))
    .filter((r) => !diet || r.menu.length), [restaurants, diet]);
  // Only offer choices that the restaurants on screen can actually match.
  const cuisines = useMemo(
    () => [...new Set(all.map((r) => r.cuisine).filter(Boolean))].sort(),
    [all]
  );
  const picks = useMemo(() => picksFrom(all), [all]);
  const showList = () => listRef.current.scrollIntoView({ behavior: scrollStyle() });
  const topRated = useMemo(() => [...all].sort((a, b) => b.rating - a.rating).slice(0, SHELF_SIZE), [all]);
  const fastest = useMemo(
    () => all.filter((r) => r.deliveryTime).sort((a, b) => maxMinutes(a) - maxMinutes(b)).slice(0, SHELF_SIZE),
    [all]
  );
  const filters = FILTERS.filter((f) => all.some(f.has));

  const matches = all.filter((r) => {
    if (query && ![r.name, r.description, ...r.menu.map((i) => i.name)]
      .some((text) => text.toLowerCase().includes(query))) return false;
    if (cuisine && r.cuisine !== cuisine) return false;
    return FILTERS.every((f) => !activeFilters.includes(f.id) || f.test(r));
  });

  // The whole list only comes on request. A search, cuisine or filter already keeps it short.
  const narrowed = Boolean(query || cuisine || activeFilters.length);
  // Start with restaurants that the rows above have not shown yet.
  const shown = new Set([...topRated, ...fastest]);
  const unseenFirst = [...matches].sort((a, b) => shown.has(a) - shown.has(b));
  const visible = narrowed ? matches : unseenFirst.slice(0, showAll ? undefined : FIRST_FEW);

  const toggleFilter = (id) =>
    setActiveFilters((prev) => (prev.includes(id) ? prev.filter((f) => f !== id) : [...prev, id]));

  const clearAll = () => {
    setCuisine('');
    setDiet('');
    setActiveFilters([]);
    setParams({}, { replace: true });
  };

  return (
    <div className="home-page">
      {!query && <HeroStage restaurants={restaurants || []} onBrowse={showList} />}

      {(cuisines.length > 1 || diet) && (
        <section className="cuisines-section" aria-labelledby="cuisines-title">
          <div className="craving">
            <h2 id="cuisines-title">What are you craving?</h2>
            <DietFilter value={diet} onChange={(id) => { setDiet(id); setCuisine(''); }} />
          </div>
          <div className="cuisines">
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
          </div>
        </section>
      )}

      {!query && all.length > SHELF_SIZE && <Shelf title="Top rated near you" restaurants={topRated} photoOf={3} />}
      {!query && picks.length > 3 && <Picks picks={picks} />}
      {!query && fastest.length > SHELF_SIZE / 2 && all.length > SHELF_SIZE && <Shelf title="Quickest to your door" restaurants={fastest} photoOf={5} />}

      <section className="restaurants-section" ref={listRef}>
        <div className="list-head">
        {query ? <h1 className="section-title">Results for “{params.get('q').trim()}”</h1>
          : <h2 className="section-title">{cuisine ? `${cuisine} restaurants` : 'More to explore'}</h2>}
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
            {all.length === 0 && !diet ? <p>No restaurants are open right now. Check back later.</p> : (
              <>
                <p>No restaurants match your search and filters.</p>
                <button className="btn-quiet" onClick={clearAll}>Show all restaurants</button>
              </>
            )}
          </div>
        )}

        <div className="restaurant-grid">
          {visible.map((restaurant) => (
            <RestaurantCard key={restaurant.id} restaurant={restaurant} diet={diet} />
          ))}
        </div>
        {visible.length < matches.length && (
          <button className="show-all" onClick={() => setShowAll(true)}>Show all {matches.length} restaurants</button>
        )}
      </section>

      {!query && all.length > 0 && <Journey onStart={showList} />}
    </div>
  );
};

export default Home;
