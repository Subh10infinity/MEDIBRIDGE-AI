import React, { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertOctagon,
  AlertTriangle,
  ArrowLeftRight,
  Building2,
  CalendarClock,
  HeartPulse,
  Pill,
  Play,
  RotateCcw,
  ShoppingCart,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import AccessibleChartWrapper from "../components/AccessibleChartWrapper";
import RiskBadge from "../components/RiskBadge";
import StatCard from "../components/StatCard";
import { api } from "../services/api";
import { formatDate } from "../utils/formatters";

const BAR_COLORS = {
  Critical: "#dc2626",
  High: "#d97706",
  Medium: "#0284c7",
  Low: "#059669",
};

export default function ExecutiveDashboard() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [simResult, setSimResult] = useState(null);
  const [simRunning, setSimRunning] = useState(false);

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await api.getDashboardInsights();
      setData(res);
    } catch (err) {
      setError(err.message || "Failed to load executive dashboard.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  const handleRunSimulation = async () => {
    setSimRunning(true);
    setError("");
    try {
      const res = await api.runMedicineShortageSimulation();
      setSimResult(res);
      await loadDashboard();
    } catch (err) {
      setError(err.message || "Failed to run Medicine X simulation.");
    } finally {
      setSimRunning(false);
    }
  };

  const handleResetSimulation = async () => {
    setSimRunning(true);
    setError("");
    try {
      await api.resetSimulation();
      setSimResult(null);
      await loadDashboard();
    } catch (err) {
      setError(err.message || "Failed to reset simulation.");
    } finally {
      setSimRunning(false);
    }
  };

  if (loading && !data) {
    return (
      <div className="py-16 text-center text-slate-600" role="status" aria-live="polite">
        Loading supply intelligence metrics...
      </div>
    );
  }

  const riskChartData = data
    ? Object.entries(data.risk_breakdown).map(([name, count]) => ({ name, count }))
    : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Executive Supply Intelligence</h1>
          <p className="text-sm text-slate-600">
            Real-time multi-facility inventory health, predictive stockouts, expiry risks, and redistribution readiness.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={handleRunSimulation}
            disabled={simRunning}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-sky-700 hover:bg-sky-800 disabled:opacity-60 text-white text-sm font-semibold shadow-sm transition-colors"
          >
            <Play className="w-4 h-4" aria-hidden="true" />
            <span>{simRunning ? "Running Simulation..." : "Run Medicine X Simulation"}</span>
          </button>
          {simResult && (
            <button
              type="button"
              onClick={handleResetSimulation}
              disabled={simRunning}
              className="inline-flex items-center gap-2 px-3 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-sm font-medium"
            >
              <RotateCcw className="w-4 h-4" aria-hidden="true" />
              <span>Reset Simulation</span>
            </button>
          )}
        </div>
      </div>

      {error && (
        <div role="alert" className="p-4 rounded-lg bg-red-50 border border-red-200 text-red-800 text-sm">
          {error}
        </div>
      )}

      {/* Interactive Medicine X Simulation Output */}
      {simResult && (
        <section
          aria-label="Medicine X Simulation Results"
          className="bg-sky-50/70 border border-sky-200 rounded-xl p-5 space-y-4"
        >
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
            <div>
              <h2 className="text-base font-bold text-slate-900">{simResult.scenario_name}</h2>
              <p className="text-xs text-slate-700">
                Medicine: <strong>{simResult.medicine_name}</strong> | Supplier Lead Time:{" "}
                <strong>{simResult.supplier_lead_time_days} days</strong>
              </p>
            </div>
            {simResult.proposed_transfer && (
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-teal-700 text-white text-xs font-semibold">
                Proposed Transfer: {simResult.proposed_transfer.recommended_quantity} units (Facility B → Facility A)
              </span>
            )}
          </div>

          <p className="text-sm text-slate-800 leading-relaxed bg-white p-3.5 rounded-lg border border-sky-100">
            {simResult.explanation}
          </p>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="bg-white rounded-lg border border-slate-200 p-4 overflow-x-auto">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-2">
                Before Redistribution
              </h3>
              <table className="w-full text-xs text-left">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-600">
                    <th className="py-2">Facility</th>
                    <th className="py-2">Stock</th>
                    <th className="py-2">ADC</th>
                    <th className="py-2">Coverage</th>
                    <th className="py-2">Risk</th>
                  </tr>
                </thead>
                <tbody>
                  {simResult.before_state.map((r) => (
                    <tr key={r.facility_id} className="border-b border-slate-100">
                      <td className="py-2 font-medium text-slate-900">{r.facility_name}</td>
                      <td className="py-2 tabular-nums">{r.available_stock}</td>
                      <td className="py-2 tabular-nums">{r.average_daily_consumption}/day</td>
                      <td className="py-2 tabular-nums">{r.days_of_stock} days</td>
                      <td className="py-2">
                        <RiskBadge level={r.risk_level} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="bg-white rounded-lg border border-slate-200 p-4 overflow-x-auto">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-2">
                Projected State After Proposed Transfer
              </h3>
              <table className="w-full text-xs text-left">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-600">
                    <th className="py-2">Facility</th>
                    <th className="py-2">Projected Stock</th>
                    <th className="py-2">Safety Stock</th>
                    <th className="py-2">Coverage</th>
                    <th className="py-2">Updated Risk</th>
                  </tr>
                </thead>
                <tbody>
                  {simResult.after_transfer_state.map((r) => (
                    <tr key={r.facility_id} className="border-b border-slate-100">
                      <td className="py-2 font-medium text-slate-900">{r.facility_name}</td>
                      <td className="py-2 font-semibold tabular-nums">{r.projected_stock}</td>
                      <td className="py-2 tabular-nums">{r.safety_stock}</td>
                      <td className="py-2 tabular-nums">{r.projected_days_of_stock} days</td>
                      <td className="py-2">
                        <RiskBadge level={r.recalculated_risk_level} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </section>
      )}

      {data && (
        <>
          {/* KPI Grid */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <StatCard
              title="Connected Facilities"
              value={data.total_facilities}
              subtitle={`${data.total_batches} active inventory batches`}
              icon={Building2}
              tone="blue"
            />
            <StatCard
              title="Tracked Medicine SKUs"
              value={data.total_medicines}
              subtitle="Separated by strength & form"
              icon={Pill}
              tone="teal"
            />
            <StatCard
              title="Critical Stockout Alerts"
              value={data.critical_stockout_alerts}
              subtitle={`${data.high_risk_medicines} additional high-risk items`}
              icon={AlertOctagon}
              tone="red"
            />
            <StatCard
              title="Network Health Score"
              value={`${data.network_health_score}%`}
              subtitle="Composite coverage & buffer index"
              icon={HeartPulse}
              tone="emerald"
            />
            <StatCard
              title="Expiry-Risk Batches"
              value={data.expiry_risk_batches}
              subtitle="Units projected to expire pre-use"
              icon={CalendarClock}
              tone="amber"
            />
            <StatCard
              title="Pending Transfers"
              value={data.pending_transfer_proposals}
              subtitle="Awaiting authorised approval"
              icon={ArrowLeftRight}
              tone="blue"
            />
            <StatCard
              title="Procurement Actions"
              value={data.procurement_recommendations_count}
              subtitle="Net of incoming transfers & POs"
              icon={ShoppingCart}
              tone="teal"
            />
            <StatCard
              title="High-Risk Medicines"
              value={data.high_risk_medicines}
              subtitle="Below safety stock or 7-day buffer"
              icon={AlertTriangle}
              tone="amber"
            />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
            <div className="lg:col-span-2">
              <AccessibleChartWrapper
                title="Network Stockout Risk Distribution"
                summary={`Risk breakdown across tracked facility-medicine pairs: Critical (${data.risk_breakdown.Critical}), High (${data.risk_breakdown.High}), Medium (${data.risk_breakdown.Medium}), Low (${data.risk_breakdown.Low}).`}
              >
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={riskChartData} margin={{ top: 10, right: 16, left: -12, bottom: 5 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="name" tick={{ fontSize: 12, fill: "#334155" }} />
                    <YAxis tick={{ fontSize: 12, fill: "#334155" }} />
                    <Tooltip />
                    <Bar dataKey="count" radius={[6, 6, 0, 0]}>
                      {riskChartData.map((entry) => (
                        <Cell key={entry.name} fill={BAR_COLORS[entry.name] || "#0284c7"} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </AccessibleChartWrapper>
            </div>

            <section className="lg:col-span-3 bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
              <div className="flex items-center justify-between mb-4">
                <h2 className="text-base font-semibold text-slate-900">Priority Stockout Alerts</h2>
                <Link
                  to="/stockout"
                  className="text-xs font-semibold text-teal-700 hover:text-teal-800 hover:underline"
                >
                  View all alerts →
                </Link>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-sm text-left">
                  <thead>
                    <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                      <th className="py-2 pr-3">Facility</th>
                      <th className="py-2 pr-3">Medicine</th>
                      <th className="py-2 pr-3">Stock</th>
                      <th className="py-2 pr-3">Coverage</th>
                      <th className="py-2 pr-3">Est. Stockout</th>
                      <th className="py-2">Risk</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.recent_alerts.map((a) => (
                      <tr key={a.id} className="border-b border-slate-100 hover:bg-slate-50">
                        <td className="py-2.5 pr-3 font-medium text-slate-900">{a.facility_name}</td>
                        <td className="py-2.5 pr-3 text-slate-700">
                          {a.medicine_name} <span className="text-xs text-slate-500">{a.strength}</span>
                        </td>
                        <td className="py-2.5 pr-3 tabular-nums">{a.usable_stock}</td>
                        <td className="py-2.5 pr-3 tabular-nums">
                          {a.days_of_stock !== null ? `${a.days_of_stock} d` : "—"}
                        </td>
                        <td className="py-2.5 pr-3 text-slate-600">{formatDate(a.estimated_stockout_date)}</td>
                        <td className="py-2.5">
                          <RiskBadge level={a.risk_level} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          </div>
        </>
      )}
    </div>
  );
}
