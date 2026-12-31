import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import * as api from '../services/api';
import AuthModal from '../components/AuthModal';
import { refreshAddresses } from '../lib/addresses';

export const AuthContext = createContext();

export const useAuth = () => useContext(AuthContext);

const readUser = () => {
  if (!localStorage.getItem('token')) return null;
  try {
    return JSON.parse(localStorage.getItem('user'));
  } catch {
    return null;
  }
};

export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(readUser);
  const [signInOpen, setSignInOpen] = useState(false);

  const start = async (getSession) => {
    try {
      const session = await getSession();
      localStorage.setItem('token', session.token);
      localStorage.setItem('user', JSON.stringify(session.user));
      setUser(session.user);
      refreshAddresses();
      return { success: true, user: session.user };
    } catch (error) {
      return { success: false, message: error.message };
    }
  };

  const login = (email, password) => start(() => api.login(email, password));
  const register = (name, email, password) => start(() => api.register(name, email, password));

  const logout = useCallback(() => {
    localStorage.removeItem('token');
    localStorage.removeItem('user');
    setUser(null);
    refreshAddresses();
  }, []);

  useEffect(() => {
    window.addEventListener('foodgy-session-expired', logout);
    return () => window.removeEventListener('foodgy-session-expired', logout);
  }, [logout]);

  return (
    <AuthContext.Provider value={{ user, login, register, logout, openSignIn: () => setSignInOpen(true) }}>
      {children}
      {signInOpen && <AuthModal onClose={() => setSignInOpen(false)} />}
    </AuthContext.Provider>
  );
};
