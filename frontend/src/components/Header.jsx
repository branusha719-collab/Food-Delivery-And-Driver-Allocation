import React, { useState, useRef, useEffect } from 'react';
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { 
  MagnifyingGlass, ShoppingCart, MapPin, 
  CaretDown, Receipt, Heart, AddressBook, Gear, SignOut, Plus, House, Moped 
} from '@phosphor-icons/react';
import { motion } from 'motion/react';
import { cn } from "@/lib/utils";
import { useAuth } from '../context/AuthContext';
import { useCart } from '../context/CartContext';
import { pickAddress, useAddresses } from '../lib/addresses';
import './Header.css';
import Logo from './Logo';

const Header = () => {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const [params] = useSearchParams();
  const { user, logout, openSignIn } = useAuth();
  const { count: cartCount } = useCart();
  const { addresses, selected } = useAddresses();
  const [isAddressOpen, setIsAddressOpen] = useState(false);
  const [isProfileOpen, setIsProfileOpen] = useState(false);
  
  const initial = (user?.name || user?.email || '?')[0].toUpperCase();
  const addressRef = useRef(null);
  const profileRef = useRef(null);

  useEffect(() => {
    const handleClickOutside = (event) => {
      if (addressRef.current && !addressRef.current.contains(event.target)) {
        setIsAddressOpen(false);
      }
      if (profileRef.current && !profileRef.current.contains(event.target)) {
        setIsProfileOpen(false);
      }
    };
    const handleKeyDown = (event) => {
      if (event.key !== 'Escape') return;
      setIsAddressOpen(false);
      setIsProfileOpen(false);
    };
    document.addEventListener('mousedown', handleClickOutside);
    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, []);

  return (
    <header className="site-header glass-surface">
      <div className="header-container">
        <Link to="/" className="brand-logo-container">
          <Logo className="brand-logo-text" />
        </Link>
        
        {/* Address Dropdown */}
        <div className="header-dropdown-container" ref={addressRef}>
          <button 
            type="button"
            aria-expanded={user ? isAddressOpen : undefined}
            className="location-selector interactive" 
            onClick={() => (user ? setIsAddressOpen(!isAddressOpen) : openSignIn())}
          >
            <MapPin size={20} weight="fill" color="var(--primary)" className="shrink-0" />
            <div className="location-text-group">
              <span className="location-title">Deliver to <CaretDown size={12} weight="bold" /></span>
              <span className="location-text">{!user ? 'Sign in to add your address' : selected?.address || 'Add your address'}</span>
            </div>
          </button>

          {user && isAddressOpen && (
            <div className="header-dropdown-menu address-menu">
              <div className="dropdown-header">Choose a delivery address</div>
              {addresses.map(addr => (
                <button 
                  key={addr.id} 
                  className={cn("header-dropdown-item", selected?.id === addr.id && "active")}
                  onClick={() => {
                    pickAddress(addr.id);
                    setIsAddressOpen(false);
                  }}
                >
                  <MapPin size={18} weight={selected?.id === addr.id ? "fill" : "regular"} className="item-icon" />
                  <div className="address-item-details">
                    <span className="address-title">{addr.label || 'Address'}</span>
                    <span className="address-desc">{addr.address}</span>
                  </div>
                </button>
              ))}
              <div className="dropdown-divider"></div>
              <Link to="/profile/addresses" className="header-dropdown-item add-new" onClick={() => setIsAddressOpen(false)}>
                <Plus size={18} className="item-icon" />
                <span className="address-title">Add an address</span>
              </Link>
            </div>
          )}
        </div>

        <div className="search-bar">
          <MagnifyingGlass size={20} color="var(--outline)" className="search-icon shrink-0" />
          <input 
            type="text" 
            aria-label="Search restaurants and dishes"
            placeholder="Search restaurants and dishes"
            value={pathname === '/' ? params.get('q') || '' : ''}
            onChange={(e) => {
              const q = e.target.value;
              navigate(q ? `/?q=${encodeURIComponent(q)}` : '/', { replace: pathname === '/' });
            }}
          />
        </div>
        
        <div className="trailing-actions">
          {/* Mobile Home Button */}
          <Link to="/" className="action-btn icon-btn mobile-only">
            <House size={24} />
            <span className="cart-text">Home</span>
          </Link>
          
          <Link to="/profile/orders" className="action-btn icon-btn" aria-label="Your orders">
            <Receipt size={24} />
            <span className="cart-text mobile-only">Orders</span>
          </Link>
          
          <button className="action-btn cart-btn" onClick={() => navigate('/order/checkout')}>
            <ShoppingCart size={24} />
            <span className="cart-text">Cart</span>
            {cartCount > 0 && (
              <motion.span key={cartCount} className="cart-count"
                initial={{ scale: 0.4 }} animate={{ scale: 1 }}
                transition={{ type: 'spring', stiffness: 500, damping: 16 }}>
                {cartCount}
              </motion.span>
            )}
          </button>
          
          {/* Profile Dropdown or Sign In */}
          {!user ? (
            <button 
              className="btn-primary" 
              style={{ padding: '8px 16px', borderRadius: 'var(--rounded-full)', fontSize: '14px' }}
              onClick={openSignIn}
            >
              Sign in
            </button>
          ) : (
            <div className="header-dropdown-container" ref={profileRef}>
              <button 
                className="action-btn user-profile interactive profile-btn"
                aria-label="Profile menu" aria-expanded={isProfileOpen}
                onClick={() => setIsProfileOpen(!isProfileOpen)}
              >
                <span className="avatar-img" aria-hidden="true">{initial}</span>
                <span className="cart-text mobile-only">Profile</span>
              </button>

              {isProfileOpen && (
                <div className="header-dropdown-menu profile-menu">
                  <div className="profile-header">
                    <div className="profile-avatar image-avatar">
                      <span className="avatar-img" aria-hidden="true">{initial}</span>
                    </div>
                    <div className="profile-info">
                      <span className="profile-name">{user.name}</span>
                      <span className="profile-phone">{user.email}</span>
                    </div>
                  </div>
                  <div className="dropdown-divider"></div>
                  {user.role === 'driver' && (
                    <Link to="/driver/dashboard" className="header-dropdown-item">
                      <Moped size={18} className="item-icon" /> Driver dashboard
                    </Link>
                  )}
                  <Link to="/profile/orders" className="header-dropdown-item" onClick={() => setIsProfileOpen(false)}>
                    <Receipt size={18} className="item-icon" /> Orders
                  </Link>
                  <Link to="/profile/favorites" className="header-dropdown-item" onClick={() => setIsProfileOpen(false)}>
                    <Heart size={18} className="item-icon" /> Favorites
                  </Link>
                  <Link to="/profile/addresses" className="header-dropdown-item" onClick={() => setIsProfileOpen(false)}>
                    <AddressBook size={18} className="item-icon" /> Addresses
                  </Link>
                  <div className="dropdown-divider"></div>
                  <Link to="/profile/settings" className="header-dropdown-item" onClick={() => setIsProfileOpen(false)}>
                    <Gear size={18} className="item-icon" /> Settings
                  </Link>
                  <button className="header-dropdown-item text-error" onClick={() => { 
                    setIsProfileOpen(false); 
                    logout(); 
                  }}>
                    <SignOut size={18} className="item-icon" /> Log out
                  </button>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </header>
  );
};

export default Header;
