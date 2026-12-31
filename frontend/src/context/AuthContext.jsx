import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import * as api from '../services/api';
import AuthModal from '../components/AuthModal';
import { refreshAddresses } from '../lib/addresses';
import { clearSession, getUser, saveSession } from '../lib/session';

export const AuthContext = createContext();

export const useAuth = () => useContext(AuthContext);

export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(getUser);
  const [signInOpen, setSignInOpen] = useState(false);

  const start = async (getSession) => {
    try {
      const session = await getSession();
      saveSession(session);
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
    clearSession();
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
