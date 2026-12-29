import React, { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { AnimatePresence, motion } from 'motion/react';
import { ArrowRight, Clock, Heart, MapPin, Minus, Plus, Star } from '@phosphor-icons/react';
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
        <div className="skeleton restaurant-hero" />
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
      <div className="restaurant-hero">
        <Photo key={restaurant.id} src={restaurant.image} fallback={restaurant.menu[0]?.image}
          name={restaurant.name} className="hero-img" />
        <div className="restaurant-info-card card-level-1">
          <div className="info-header">
            <h1>{restaurant.name}</h1>
            {restaurant.rating && (
              <div className="rating-badge large"><Star size={16} weight="fill" /> {restaurant.rating}</div>
            )}
            <button className="favorite-btn" aria-pressed={isFavorite}
              aria-label={isFavorite ? 'Remove from favorites' : 'Save to favorites'}
              onClick={() => toggleFavorite(restaurant)}>
              <Heart size={24} weight={isFavorite ? 'fill' : 'regular'} />
            </button>
          </div>
          <p className="cuisine-tags">{restaurant.description}</p>
          <div className="info-meta">
            {(restaurant.address || restaurant.distance) && (
              <span><MapPin size={16} /> {restaurant.address || `${restaurant.distance} away`}</span>
            )}
            {restaurant.deliveryTime && <span><Clock size={16} /> {restaurant.deliveryTime}</span>}
          </div>
        </div>
      </div>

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
          {menu.map((item, index) => {
            const quantity = cart.restaurant?.id === restaurant.id ? cart.quantityOf(item.id) : 0;
            return (
              <motion.div key={item.id}
                className={`menu-item-card card-level-1 ${item.available ? '' : 'sold-out'} ${item.image ? '' : 'no-photo'}`}
                initial={{ opacity: 0, y: 20 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true }}
                transition={{ delay: (index % 3) * 0.06, duration: 0.4, ease: [0.22, 1, 0.36, 1] }}>
                <div className="menu-item-content">
                  {item.dietary && (
                    <div className="dietary-badge" data-type={item.dietary} title={item.dietary}>
                      <div className="inner-dot"></div>
                    </div>
                  )}
                  <h3>{item.name}</h3>
                  <p className="item-price">{money(item.price)}</p>
                  <p className="item-desc">{item.description}</p>
                </div>
                <div className="menu-item-image">
                  {item.image && <Photo src={item.image} name={item.name} className="menu-photo" />}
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
              </motion.div>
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
