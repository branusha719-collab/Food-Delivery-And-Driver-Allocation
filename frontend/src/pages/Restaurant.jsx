import React, { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { AnimatePresence, motion } from 'motion/react';
import { ArrowRight, Heart, MagnifyingGlass, Minus, Plus, Star } from '@phosphor-icons/react';
import { DietFilter, DietMark } from '../components/Diet';
import DishSheet from '../components/DishSheet';
import Photo from '../components/Photo';
import { useCart } from '../context/CartContext';
import { getRestaurant } from '../services/api';
import { toggleFavorite, useFavorites } from '../lib/favorites';
import { dietOf, useDiet } from '../lib/diet';
import { money } from '../lib/order';
import './Restaurant.css';

const SORTS = {
  menu: { label: 'Menu order' },
  low: { label: 'Price: low to high', compare: (a, b) => a.price - b.price },
  high: { label: 'Price: high to low', compare: (a, b) => b.price - a.price },
};

/** "Add", then a stepper once the dish is in the cart. */
const AddControl = ({ restaurant, item }) => {
  const cart = useCart();
  const quantity = cart.restaurant?.id === restaurant.id ? cart.quantityOf(item.id) : 0;
  if (!item.available) return <span className="sold-out-label">Sold out</span>;
  if (!quantity) {
    return (
      <button className="add-btn" aria-label={`Add ${item.name}`} onClick={(event) => cart.add(restaurant, item, event.currentTarget)}>
        <Plus size={16} weight="bold" /> Add
      </button>
    );
  }
  return (
    <div className="qty-control-btn">
      <button aria-label={`Remove one ${item.name}`} onClick={() => cart.setQuantity(item, quantity - 1)}>
        <Minus size={16} weight="bold" />
      </button>
      <span className="qty-value" aria-live="polite"><span key={quantity} className="count-step">{quantity}</span></span>
      <button aria-label={`Add one more ${item.name}`} onClick={(event) => cart.add(restaurant, item, event.currentTarget)}>
        <Plus size={16} weight="bold" />
      </button>
    </div>
  );
};

const Restaurant = () => {
  const { id } = useParams();
  const cart = useCart();
  const favorites = useFavorites();
  const [restaurant, setRestaurant] = useState(null);
  const [error, setError] = useState('');
  const [category, setCategory] = useState('');
  const [diet, setDiet] = useDiet();
  const [search, setSearch] = useState('');
  const [sort, setSort] = useState('menu');
  const [open, setOpen] = useState(null); // the dish shown up close

  const load = useCallback(() => {
    setRestaurant(null);
    setError('');
    setCategory('');
    getRestaurant(id).then(setRestaurant).catch((err) => setError(err.message));
  }, [id]);
  useEffect(load, [load]);

  if (error) {
    return (
      <div className="restaurant-message">
        <h1>We couldn't open this restaurant</h1>
        <p>{error}</p>
        <button className="btn-primary" onClick={load}>Try again</button>{' '}
        <Link to="/" className="btn-quiet">See all restaurants</Link>
      </div>
    );
  }
  if (!restaurant) {
    return (
      <div className="restaurant-page" role="status" aria-label="Loading menu">
        <div className="skeleton kitchen-skeleton" />
        <div className="menu-section menu-grid">
          {Array.from({ length: 6 }, (_, i) => <div key={i} className="skeleton menu-skeleton" />)}
        </div>
      </div>
    );
  }

  const categories = [...new Set(restaurant.menu.map((item) => item.category).filter(Boolean))];
  const words = search.trim().toLowerCase();
  const menu = restaurant.menu.filter((item) => (!category || item.category === category)
    && (!diet || dietOf(item) === diet)
    && `${item.name} ${item.description}`.toLowerCase().includes(words));
  if (SORTS[sort].compare) menu.sort(SORTS[sort].compare);
  const count = (id) => restaurant.menu.filter((item) => dietOf(item) === id).length;
  const isFavorite = favorites.some((f) => f.id === restaurant.id);

  return (
    <div className="restaurant-page">
      <header className="kitchen bleed">
        <div className="kitchen-inner">
          <div className="kitchen-copy">
            <h1>{restaurant.name}</h1>
            <p>
              {[restaurant.cuisine || restaurant.description, restaurant.deliveryTime, restaurant.address
                || (restaurant.distance && `${restaurant.distance} away`)].filter(Boolean).join(', ')}
            </p>
            {count('veg') > 0 && (
              <p className="kitchen-diet"><DietMark id="veg" />
                {restaurant.pureVeg ? 'Everything here is vegetarian' : `${count('veg')} of ${restaurant.menu.length} dishes are vegetarian`}</p>
            )}
            <div className="kitchen-actions">
              {restaurant.rating && <span className="kitchen-rating"><Star size={20} weight="fill" /> {restaurant.rating}</span>}
              <button className="favorite-btn" aria-pressed={isFavorite} onClick={() => toggleFavorite(restaurant)}>
                <Heart size={22} weight={isFavorite ? 'fill' : 'bold'} /> {isFavorite ? 'Saved' : 'Save'}
              </button>
            </div>
          </div>
          <div className="kitchen-plates" aria-hidden="true">
            {restaurant.menu.filter((item) => item.image).slice(0, 3).map((item, index) => (
              <motion.div key={item.id} className={`kitchen-plate kitchen-plate-${index}`}
                initial={{ x: 260, rotate: 120 }} animate={{ x: 0, rotate: 0 }}
                transition={{ delay: index * 0.09, type: 'spring', stiffness: 70, damping: 14 }}>
                <Photo src={item.image.replace(/\/preview$/, '')} fallback={item.image} name={item.name} className="kitchen-photo" />
              </motion.div>
            ))}
          </div>
        </div>
      </header>

      <div className="menu-section">
        {categories.length > 1 && (
          <div className="menu-categories" aria-label="Menu sections">
            {['', ...categories].map((name) => (
              <button key={name} aria-pressed={category === name}
                className={`category-pill ${category === name ? 'active' : ''}`}
                onClick={() => setCategory(name)}>
                {name || 'Everything'}
              </button>
            ))}
          </div>
        )}
        {restaurant.menu.length === 0 ? <p>This restaurant hasn't added any dishes yet.</p> : (
          <div className="menu-tools">
            <DietFilter value={diet} onChange={setDiet} />
            <label className="menu-search">
              <MagnifyingGlass size={18} />
              <input type="search" placeholder="Search this menu" aria-label="Search this menu" value={search}
                onChange={(e) => setSearch(e.target.value)} />
            </label>
            <label className="menu-sort">
              Sort by
              <select value={sort} onChange={(e) => setSort(e.target.value)}>
                {Object.entries(SORTS).map(([id, { label }]) => <option key={id} value={id}>{label}</option>)}
              </select>
            </label>
          </div>
        )}
        {restaurant.menu.length > 0 && menu.length === 0 && (
          <div className="menu-none">
            <p>No dishes at {restaurant.name} match.</p>
            <button className="btn-quiet" onClick={() => { setDiet(''); setSearch(''); setCategory(''); }}>Show the whole menu</button>
          </div>
        )}

        <div className="menu-grid">
          {menu.map((item) => {
            return (
              <article key={item.id} className={`menu-item-card ${item.available ? '' : 'sold-out'}`}>
                <button className="dish-open" onClick={() => setOpen(item)}>
                  <Photo src={(item.image || '').replace(/\/preview$/, '')} fallback={item.image} name={item.name} className="menu-photo" />
                  <h3><DietMark item={item} /> {item.name}</h3>
                </button>
                <p className="item-desc">{item.description}</p>
                <div className="item-foot">
                  <span className="item-price">{money(item.price)}</span>
                  <AddControl restaurant={restaurant} item={item} />
                </div>
              </article>
            );
          })}
        </div>
      </div>

      {open && (
        <DishSheet dish={open} restaurant={restaurant} onClose={() => setOpen(null)}>
          <AddControl restaurant={restaurant} item={open} />
        </DishSheet>
      )}

      <AnimatePresence>
      {cart.count > 0 && (
        <motion.div className="floating-cart"
          initial={{ y: 120, x: '-50%' }} animate={{ y: 0, x: '-50%' }} exit={{ y: 120, x: '-50%' }}
          transition={{ type: 'spring', stiffness: 320, damping: 28 }}>
          <div className="cart-summary">
            <span className="cart-items">{cart.count} item{cart.count > 1 ? 's' : ''} from {cart.restaurant.name}</span>
            <span className="cart-total">{money(cart.subtotal)}</span>
          </div>
          <Link to="/order/checkout" className="btn-primary checkout-btn">
            Checkout <ArrowRight size={16} weight="bold" />
          </Link>
        </motion.div>
      )}
      </AnimatePresence>
    </div>
  );
};

export default Restaurant;
