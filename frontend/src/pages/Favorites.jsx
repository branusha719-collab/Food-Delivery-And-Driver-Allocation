import React from 'react';
import { Link } from 'react-router-dom';
import { Heart, Trash } from '@phosphor-icons/react';
import Photo from '../components/Photo';
import { toggleFavorite, useFavorites } from '../lib/favorites';
import './ProfilePages.css';

const Favorites = () => {
  const favorites = useFavorites();

  return (
    <div className="profile-page">
      <div className="profile-page-header">
        <h1>Favorites</h1>
        <p className="subtitle">Your go-to restaurants, saved on this device</p>
      </div>

      {favorites.length === 0 ? (
        <div className="empty-state">
          <Heart size={64} weight="thin" />
          <h3>No favorites yet</h3>
          <p>Open a restaurant and tap the heart to save it here.</p>
          <Link to="/" className="btn-primary-link">See restaurants</Link>
        </div>
      ) : (
        <div className="favorites-grid">
          {favorites.map(fav => (
            <div key={fav.id} className="favorite-card">
              <div className="favorite-img-wrapper">
                <Photo src={fav.image} name={fav.name} className="restaurant-image" />
                <button className="remove-fav-btn" onClick={() => toggleFavorite(fav)} aria-label={`Remove ${fav.name} from favorites`}>
                  <Trash size={16} />
                </button>
              </div>
              <div className="favorite-info">
                <div className="favorite-top-row"><h3>{fav.name}</h3></div>
                <span className="fav-categories">{fav.description}</span>
              </div>
              <Link to={`/restaurant/${fav.id}`} className="btn-order-now">See menu</Link>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

export default Favorites;
