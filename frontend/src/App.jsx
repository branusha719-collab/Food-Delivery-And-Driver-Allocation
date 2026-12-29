import React, { useEffect } from 'react'
import { motion } from 'motion/react'
import { Navigate, Outlet, Route, Routes, useLocation } from 'react-router-dom'
import './App.css'
import Header from './components/Header'
import Assistant from './components/Assistant'
import { features } from './services/api'
import Home from './pages/Home'
import Restaurant from './pages/Restaurant'
import Checkout from './pages/Checkout'
import OrderTracker from './pages/OrderTracker'
import Orders from './pages/Orders'
import Favorites from './pages/Favorites'
import Payments from './pages/Payments'
import Addresses from './pages/Addresses'
import Settings from './pages/Settings'
import DriverDashboard from './pages/DriverDashboard'
import DriverLogin from './pages/DriverLogin'

const CustomerLayout = () => {
  const { pathname } = useLocation()
  return (
    <div className="app-container">
      <Header />
      {/* Opacity only: a transform here would trap the floating cart inside the page. */}
      <motion.main key={pathname} className="main-content"
        initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.25 }}>
        <Outlet />
      </motion.main>
      {features.assistant && <Assistant />}
    </div>
  )
}

function App() {
  const { pathname } = useLocation()
  useEffect(() => { window.scrollTo(0, 0) }, [pathname])

  return (
    <Routes>
      <Route element={<CustomerLayout />}>
        <Route path="/" element={<Home />} />
        <Route path="/restaurant/:id" element={<Restaurant />} />
        <Route path="/order/checkout" element={<Checkout />} />
        <Route path="/order/:id" element={<OrderTracker />} />

        {/* Profile Routes */}
        <Route path="/profile/orders" element={<Orders />} />
        <Route path="/profile/favorites" element={<Favorites />} />
        <Route path="/profile/payments" element={<Payments />} />
        <Route path="/profile/addresses" element={<Addresses />} />
        <Route path="/profile/settings" element={<Settings />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>

      {/* Drivers get their own screens, without the shop's search and cart */}
      <Route path="/driver" element={<Navigate to="/driver/dashboard" replace />} />
      <Route path="/driver/login" element={<DriverLogin />} />
      <Route path="/driver/dashboard" element={<DriverDashboard />} />
    </Routes>
  )
}

export default App
