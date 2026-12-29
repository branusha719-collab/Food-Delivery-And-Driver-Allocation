import React from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import { MotionConfig } from 'motion/react'
import '@fontsource-variable/epilogue'
import '@fontsource-variable/plus-jakarta-sans'
import './index.css'
import './buttons.css'
import App from './App'
import { AuthProvider } from './context/AuthContext'
import { CartProvider } from './context/CartContext'

createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <MotionConfig reducedMotion="user">
    {/* Without transitions, fast typing in the search box (kept in the URL) loses no letters. */}
    <BrowserRouter useTransitions={false}>
      <AuthProvider>
        <CartProvider>
          <App />
        </CartProvider>
      </AuthProvider>
    </BrowserRouter>
    </MotionConfig>
  </React.StrictMode>
)
