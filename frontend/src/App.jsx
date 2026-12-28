import React, { useEffect } from 'react'
import { Navigate, Outlet, Route, Routes, useLocation } from 'react-router-dom'
import './App.css'
import Header from './components/Header'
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

const CustomerLayout = () => (
  <div className="app-container">
    <Header />
    <main className="main-content">
      <Outlet />
    </main>
  </div>
)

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
