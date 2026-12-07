import React, { useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  ArrowLeftRight,
  Boxes,
  BrainCircuit,
  CalendarClock,
  LayoutDashboard,
  LogOut,
  Menu,
  ShoppingCart,
  TrendingUp,
  X,
} from "lucide-react";
import { useAuth } from "../hooks/useAuth";

const NAV_ITEMS = [
  { to: "/", label: "Executive Dashboard", icon: LayoutDashboard, end: true },
  { to: "/inventory", label: "Inventory Management", icon: Boxes },
  { to: "/forecasting", label: "Demand Forecasting", icon: TrendingUp },
  { to: "/stockout", label: "Stockout Intelligence", icon: AlertTriangle },
  { to: "/expiry", label: "Expiry Intelligence", icon: CalendarClock },
  { to: "/redistribution", label: "Redistribution Centre", icon: ArrowLeftRight },
  { to: "/procurement", label: "Procurement Planner", icon: ShoppingCart },
  { to: "/insights", label: "AI Insights", icon: BrainCircuit },
];

export default function DashboardLayout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);

  const handleLogout = () => {
    logout();
    navigate("/login");
  };

  const navContent = (
    <nav aria-label="Primary navigation" className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
      {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
        <NavLink
          key={to}
          to={to}
          end={end}
          onClick={() => setMobileOpen(false)}
          className={({ isActive }) =>
            `flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
              isActive
                ? "bg-teal-600 text-white shadow-sm"
                : "text-slate-300 hover:bg-slate-800 hover:text-white"
            }`
          }
        >
          <Icon className="w-4 h-4 shrink-0" aria-hidden="true" />
          <span>{label}</span>
        </NavLink>
      ))}
    </nav>
  );

  return (
    <div className="min-h-screen flex bg-slate-50">
      <a href="#main-content" className="sr-only sr-only-focusable">
        Skip to main content
      </a>

      {/* Desktop sidebar */}
      <aside className="hidden lg:flex lg:flex-col lg:w-64 bg-navy-900 text-white shrink-0">
        <div className="px-5 py-5 border-b border-slate-800 flex items-center gap-3">
          <div className="w-9 h-9 rounded-lg bg-teal-600 flex items-center justify-center shrink-0">
            <Activity className="w-5 h-5 text-white" aria-hidden="true" />
          </div>
          <div>
            <p className="font-bold text-base tracking-tight">MediBridge AI</p>
            <p className="text-[11px] text-teal-300">Supply Intelligence</p>
          </div>
        </div>
        {navContent}
        <div className="p-4 border-t border-slate-800 text-xs text-slate-300 space-y-2">
          <div className="bg-slate-800/80 rounded-lg p-3">
            <p className="font-semibold text-white truncate">{user?.full_name}</p>
            <p className="text-teal-300 font-mono text-[11px] mt-0.5">{user?.role}</p>
          </div>
          <button
            type="button"
            onClick={handleLogout}
            className="w-full flex items-center justify-center gap-2 px-3 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 font-medium transition-colors"
          >
            <LogOut className="w-4 h-4" aria-hidden="true" />
            <span>Sign out</span>
          </button>
        </div>
      </aside>

      {/* Mobile sidebar drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden flex">
          <div
            className="fixed inset-0 bg-slate-900/60"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-50 w-72 bg-navy-900 text-white flex flex-col h-full">
            <div className="px-5 py-4 border-b border-slate-800 flex items-center justify-between">
              <span className="font-bold text-base">MediBridge AI</span>
              <button
                type="button"
                onClick={() => setMobileOpen(false)}
                aria-label="Close navigation menu"
                className="p-1.5 rounded-lg text-slate-300 hover:bg-slate-800"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            {navContent}
            <div className="p-4 border-t border-slate-800">
              <button
                type="button"
                onClick={handleLogout}
                className="w-full flex items-center justify-center gap-2 px-3 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 text-sm font-medium"
              >
                <LogOut className="w-4 h-4" aria-hidden="true" />
                <span>Sign out</span>
              </button>
            </div>
          </aside>
        </div>
      )}

      {/* Main area */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="bg-white border-b border-slate-200 px-4 sm:px-6 py-3 flex items-center justify-between gap-4 sticky top-0 z-20">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation menu"
              className="lg:hidden p-2 rounded-lg text-slate-600 hover:bg-slate-100"
            >
              <Menu className="w-5 h-5" />
            </button>
            <span className="inline-flex items-center gap-2 text-xs font-medium text-teal-800 bg-teal-50 border border-teal-200 px-3 py-1 rounded-full">
              <span className="w-2 h-2 rounded-full bg-teal-600" aria-hidden="true" />
              Simulated Multi-Facility Dataset Active
            </span>
          </div>
          <div className="text-xs text-slate-600 hidden sm:block">
            Signed in as <strong className="text-slate-900">{user?.username}</strong> ({user?.role})
          </div>
        </header>

        <main id="main-content" className="flex-1 p-4 sm:p-6 lg:p-8 max-w-7xl w-full mx-auto">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
