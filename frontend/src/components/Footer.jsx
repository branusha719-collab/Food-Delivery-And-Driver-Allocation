import React from 'react';
import { Link } from 'react-router-dom';
import { AREAS } from '../lib/areas';
import './Footer.css';
import Logo from './Logo';

const Footer = () => (
  <footer className="site-footer">
    <div className="footer-inner">
      <div>
        <Logo className="footer-brand" />
        <p>Food from Bengaluru's kitchens, with every step in view.</p>
        <p className="footer-note">A student project by team 404 Error Found. Orders are for demonstration.</p>
      </div>
      <nav aria-label="Your account">
        <h2>Your food</h2>
        <Link to="/">Restaurants</Link>
        <Link to="/profile/orders">Your orders</Link>
        <Link to="/profile/favorites">Favorites</Link>
        <Link to="/profile/addresses">Addresses</Link>
      </nav>
      <nav aria-label="Work with us">
        <h2>Work with us</h2>
        <Link to="/driver/login">Driver sign in</Link>
      </nav>
      <div>
        <h2>Where we deliver</h2>
        <p>{AREAS.map((area) => area.name).join(', ')}</p>
      </div>
    </div>
  </footer>
);

export default Footer;
