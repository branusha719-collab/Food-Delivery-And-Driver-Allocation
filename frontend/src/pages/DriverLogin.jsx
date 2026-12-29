import React, { useState } from 'react';
import { Link, Navigate } from 'react-router-dom';
import { WarningCircle } from '@phosphor-icons/react';
import { useAuth } from '../context/AuthContext';
import './Driver.css';
import Logo from '../components/Logo';

const DriverLogin = () => {
  const { user, login, logout } = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  if (user?.role === 'driver') return <Navigate to="/driver/dashboard" replace />;

  const handleSubmit = async (event) => {
    event.preventDefault();
    setLoading(true);
    setError('');
    const result = await login(email, password);
    if (!result.success) {
      setError(result.message);
    } else if (result.user.role !== 'driver') {
      logout();
      setError("This account isn't a driver account. Sign in with the one you were given for deliveries.");
    }
    setLoading(false);
  };

  return (
    <main className="driver-login">
      <form onSubmit={handleSubmit}>
        <Logo className="brand-logo-text" />
        <h1>Driver sign in</h1>
        {error && (
          <p className="notice notice-error" role="alert"><WarningCircle size={20} weight="fill" /> {error}</p>
        )}
        <label className="field">
          Email
          <input type="email" autoComplete="username" required value={email}
            pattern=".+@.+\..+" title="Use a full email address, like name@example.com"
            onChange={(e) => setEmail(e.target.value)} />
        </label>
        <label className="field">
          Password
          <input type="password" autoComplete="current-password" pattern=".{1,72}"
            title="Passwords have at most 72 characters" required value={password}
            onChange={(e) => setPassword(e.target.value)} />
        </label>
        <button type="submit" className="btn-primary" disabled={loading}>
          {loading ? 'Signing in…' : 'Sign in'}
        </button>
        <Link to="/">Ordering food instead?</Link>
      </form>
    </main>
  );
};

export default DriverLogin;
