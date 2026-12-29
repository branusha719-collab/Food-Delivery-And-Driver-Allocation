import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { X } from '@phosphor-icons/react';
import { useAuth } from '../context/AuthContext';
import { useDialog } from '../lib/useDialog';
import './AuthModal.css';

const AuthModal = ({ onClose }) => {
  const { login, register } = useAuth();
  const navigate = useNavigate();
  const dialogRef = useDialog(onClose);
  const [isLogin, setIsLogin] = useState(true);
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    let result;
    if (isLogin) {
      result = await login(email, password);
    } else {
      result = await register(name, email, password);
    }

    if (result.success) {
      onClose();
      if (result.user.role === 'driver') navigate('/driver/dashboard');
    } else {
      setError(result.message);
      setLoading(false);
    }
  };

  return (
    <div className="modal-overlay" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div ref={dialogRef} className="modal-content" role="dialog" aria-modal="true" aria-label={isLogin ? 'Sign in' : 'Create account'}>
        <button className="close-btn" aria-label="Close" onClick={onClose}>
          <X size={24} weight="bold" />
        </button>
        
        <h2>{isLogin ? 'Sign in' : 'Create account'}</h2>
        
        {error && <div className="auth-error" role="alert">{error}</div>}
        
        <form className="auth-form" onSubmit={handleSubmit}>
          {!isLogin && (
            <div className="form-group">
              <label htmlFor="auth-name">Name</label>
              <input id="auth-name" autoComplete="name" minLength={2} maxLength={100}
                pattern=".*\S.*\S.*" title="Enter at least 2 letters"
                type="text" 
                value={name} 
                onChange={(e) => setName(e.target.value)}
                required={!isLogin}
              />
            </div>
          )}
          
          <div className="form-group">
            <label htmlFor="auth-email">Email</label>
            <input id="auth-email" autoComplete="email" autoFocus
              pattern=".+@.+\..+" title="Use a full email address, like name@example.com"
              type="email" 
              value={email} 
              onChange={(e) => setEmail(e.target.value)}
              required
            />
          </div>
          
          <div className="form-group">
            <label htmlFor="auth-password">Password{!isLogin && ' (at least 8 characters)'}</label>
            <input id="auth-password" autoComplete={isLogin ? 'current-password' : 'new-password'} minLength={isLogin ? undefined : 8}
              pattern=".{1,72}" title="Passwords have at most 72 characters"
              type="password" 
              value={password} 
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </div>
          
          <button type="submit" className="btn-primary" disabled={loading}>
            {loading ? 'Please wait...' : (isLogin ? 'Sign in' : 'Sign up')}
          </button>
        </form>

        <div className="toggle-auth">
          {isLogin ? "Don't have an account? " : "Already have an account? "}
          <button onClick={() => {
            setIsLogin(!isLogin);
            setError('');
          }}>
            {isLogin ? 'Sign up' : 'Sign in'}
          </button>
        </div>
        <p className="toggle-auth"><Link to="/driver/login" onClick={onClose}>Delivering for Foodgy? Driver sign in</Link></p>
      </div>
    </div>
  );
};

export default AuthModal;
