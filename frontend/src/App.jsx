import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./hooks/useAuth";
import DashboardLayout from "./layouts/DashboardLayout";
import ExecutiveDashboard from "./pages/ExecutiveDashboard";
import ExpiryPage from "./pages/ExpiryPage";
import ForecastingPage from "./pages/ForecastingPage";
import InsightsPage from "./pages/InsightsPage";
import InventoryPage from "./pages/InventoryPage";
import LoginPage from "./pages/LoginPage";
import ProcurementPage from "./pages/ProcurementPage";
import RedistributionPage from "./pages/RedistributionPage";
import StockoutPage from "./pages/StockoutPage";

function ProtectedRoute({ children }) {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center text-slate-600" role="status">
        Verifying session...
      </div>
    );
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  return children;
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        path="/"
        element={
          <ProtectedRoute>
            <DashboardLayout />
          </ProtectedRoute>
        }
      >
        <Route index element={<ExecutiveDashboard />} />
        <Route path="inventory" element={<InventoryPage />} />
        <Route path="forecasting" element={<ForecastingPage />} />
        <Route path="stockout" element={<StockoutPage />} />
        <Route path="expiry" element={<ExpiryPage />} />
        <Route path="redistribution" element={<RedistributionPage />} />
        <Route path="procurement" element={<ProcurementPage />} />
        <Route path="insights" element={<InsightsPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </BrowserRouter>
  );
}
