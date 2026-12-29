import React, { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { AnimatePresence, motion } from 'motion/react';
import { ArrowRight, Heart, Minus, Plus, Star } from '@phosphor-icons/react';
import Photo from '../components/Photo';
import { useCart } from '../context/CartContext';
import { getRestaurant } from '../services/api';
import { toggleFavorite, useFavorites } from '../lib/favorites';
import { money } from '../lib/order';
import './Restaurant.css';

const Restaurant = () => {
  const { id } = useParams();
  const cart = useCart();
  const favorites = useFavorites();
  const [restaurant, setRestaurant] = useState(null);
  const [error, setError] = useState('');
  const [category, setCategory] = useState('');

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
  const menu = restaurant.menu.filter((item) => !category || item.category === category);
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
        {menu.length === 0 && <p>This restaurant hasn't added any dishes yet.</p>}

        <div className="menu-grid">
          {menu.map((item) => {
            const quantity = cart.restaurant?.id === restaurant.id ? cart.quantityOf(item.id) : 0;
            return (
              <article key={item.id} className={`menu-item-card ${item.available ? '' : 'sold-out'}`}>
                <Photo src={(item.image || '').replace(/\/preview$/, '')} fallback={item.image} name={item.name} className="menu-photo" />
                <h3>{item.name}</h3>
                {item.dietary && (
                  <p className="item-diet">
                    <span className="dietary-badge" data-type={item.dietary}><span className="inner-dot" /></span>
                    {item.dietary === 'Veg' ? 'Vegetarian' : 'Not vegetarian'}
                  </p>
                )}
                <p className="item-desc">{item.description}</p>
                <div className="item-foot">
                  <span className="item-price">{money(item.price)}</span>
                  {!item.available ? (
                    <span className="sold-out-label">Sold out</span>
                  ) : quantity === 0 ? (
                    <button className="add-btn" aria-label={`Add ${item.name}`} onClick={() => cart.add(restaurant, item)}>
                      <Plus size={16} weight="bold" /> Add
                    </button>
                  ) : (
                    <div className="qty-control-btn">
                      <button aria-label={`Remove one ${item.name}`} onClick={() => cart.setQuantity(item, quantity - 1)}>
                        <Minus size={16} weight="bold" />
                      </button>
                      <span className="qty-value" aria-live="polite">{quantity}</span>
                      <button aria-label={`Add one more ${item.name}`} onClick={() => cart.add(restaurant, item)}>
                        <Plus size={16} weight="bold" />
                      </button>
                    </div>
                  )}
                </div>
              </article>
            );
          })}
        </div>
      </div>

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
