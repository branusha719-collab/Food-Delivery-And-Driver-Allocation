import React, { useState } from 'react';
import { Moon, User } from '@phosphor-icons/react';
import { useAuth } from '../context/AuthContext';
import './ProfilePages.css';

const Settings = () => {
  const { user, openSignIn } = useAuth();
  const [darkMode, setDarkMode] = useState(() => document.documentElement.classList.contains('dark'));

  // index.html reads the saved theme before the app starts.
  const toggleDarkMode = () => {
    document.documentElement.classList.toggle('dark', !darkMode);
    localStorage.setItem('foodgy_theme', darkMode ? 'light' : 'dark');
    setDarkMode(!darkMode);
  };

  return (
    <div className="profile-page">
      <div className="profile-page-header">
        <h1>Settings</h1>
        <p className="subtitle">Your account and how the app looks</p>
      </div>

      <div className="settings-section">
        <h2 className="settings-section-title"><User size={20} /> Account</h2>
        <div className="settings-card">
          {user ? [['Name', user.name], ['Email', user.email]].map(([label, value]) => (
            <div key={label} className="settings-row">
              <div className="settings-row-label">{label}</div>
              <span className="settings-row-value">{value}</span>
            </div>
          )) : (
            <div className="settings-row">
              <div className="settings-row-label">You're not signed in</div>
              <button className="btn-primary" onClick={openSignIn}>Sign in</button>
            </div>
          )}
        </div>
      </div>

      <div className="settings-section">
        <h2 className="settings-section-title"><Moon size={20} /> Appearance</h2>
        <div className="settings-card">
          <label className="settings-row">
            <span>
              <span className="settings-row-label">Dark mode</span>
              <span className="settings-row-desc">Easier on the eyes at night</span>
            </span>
            <span className="toggle-switch">
              <input type="checkbox" checked={darkMode} onChange={toggleDarkMode} />
              <span className="toggle-slider"></span>
            </span>
          </label>
        </div>
      </div>
    </div>
  );
};

export default Settings;
