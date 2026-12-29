import { Navigate, Route, Routes } from "react-router-dom";
import Landing from "./auth/Landing.jsx";
import Login from "./auth/Login.jsx";
import ProtectedRoute from "./auth/ProtectedRoute.jsx";
import OrdersBoard from "./restaurant/OrdersBoard.jsx";
import MenuManager from "./restaurant/MenuManager.jsx";
import Analytics from "./restaurant/Analytics.jsx";
import Hotspots from "./admin/Hotspots.jsx";
import Briefing from "./admin/Briefing.jsx";
import Experiments from "./admin/Experiments.jsx";
import RiskCheck from "./admin/RiskCheck.jsx";
import ModelStatus from "./admin/ModelStatus.jsx";
import AdminLayout from "./admin/AdminLayout.jsx";
import Metrics from "./admin/Metrics.jsx";
import Users from "./admin/Users.jsx";
import Drivers from "./admin/Drivers.jsx";
import AuditLogs from "./admin/AuditLogs.jsx";
import OrderExport from "./admin/OrderExport.jsx";
import DataUpload from "./admin/DataUpload.jsx";
import Reports from "./reports/Reports.jsx";
import OwnShell from "./restaurant/OwnShell.jsx";

import DriverDashboard from "./driver/DriverDashboard.jsx";

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/login" element={<Login />} />
      <Route path="/restaurant" element={<ProtectedRoute role="restaurant"><OrdersBoard /></ProtectedRoute>} />
      <Route path="/restaurant/menu" element={<ProtectedRoute role="restaurant"><MenuManager /></ProtectedRoute>} />
      <Route path="/restaurant/analytics" element={<ProtectedRoute role="restaurant"><Analytics /></ProtectedRoute>} />
      <Route path="/restaurant/reports" element={<ProtectedRoute role="restaurant"><OwnShell><Reports /></OwnShell></ProtectedRoute>} />
      <Route path="/driver" element={<ProtectedRoute role="driver"><DriverDashboard /></ProtectedRoute>} />
      <Route path="/admin" element={<ProtectedRoute role="admin"><AdminLayout /></ProtectedRoute>}>
        <Route index element={<Metrics />} />
        <Route path="hotspots" element={<Hotspots />} />
        <Route path="briefing" element={<Briefing />} />
        <Route path="experiments" element={<Experiments />} />
        <Route path="risk" element={<RiskCheck />} />
        <Route path="models" element={<ModelStatus />} />
        <Route path="reports" element={<Reports />} />
        <Route path="upload" element={<DataUpload />} />
        <Route path="export" element={<OrderExport />} />
        <Route path="users" element={<Users />} />
        <Route path="drivers" element={<Drivers />} />
        <Route path="audit" element={<AuditLogs />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
