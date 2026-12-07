import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import RiskBadge from "../components/RiskBadge";
import { api } from "../services/api";
import { formatDate } from "../utils/formatters";

export default function StockoutPage() {
  const [alerts, setAlerts] = useState([]);
  const [includeLow, setIncludeLow] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    setLoading(true);
    api
      .getStockoutAlerts({ include_low: includeLow })
      .then(setAlerts)
      .catch((err) => setError(err.message || "Failed to load stockout intelligence."))
      .finally(() => setLoading(false));
  }, [includeLow]);

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Predictive Stockout Intelligence</h1>
          <p className="text-sm text-slate-600">
            Calculates Days of Stock (DOS), Reorder Points (ROP), and whether supplier procurement can arrive before stockout.
          </p>
        </div>
        <label className="inline-flex items-center gap-2 text-sm font-medium text-slate-700 bg-white border border-slate-300 px-3 py-2 rounded-lg cursor-pointer">
          <input
            type="checkbox"
            checked={includeLow}
            onChange={(e) => setIncludeLow(e.target.checked)}
            className="rounded border-slate-300 text-teal-600"
          />
          <span>Include Low-Risk Items</span>
        </label>
      </div>

      {error && (
        <div role="alert" className="p-3.5 rounded-lg bg-red-50 border border-red-200 text-red-800 text-sm">
          {error}
        </div>
      )}

      <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-600">
              <tr>
                <th className="py-3 px-4">Risk</th>
                <th className="py-3 px-4">Facility</th>
                <th className="py-3 px-4">Medicine</th>
                <th className="py-3 px-4">Usable Stock</th>
                <th className="py-3 px-4">Forecast / Day</th>
                <th className="py-3 px-4">DOS</th>
                <th className="py-3 px-4">ROP</th>
                <th className="py-3 px-4">Stockout Date</th>
                <th className="py-3 px-4">Lead-Time Safe?</th>
                <th className="py-3 px-4">Explain</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr>
                  <td colSpan="10" className="py-8 text-center text-slate-500">
                    Evaluating facility-medicine stockout risk...
                  </td>
                </tr>
              ) : alerts.length === 0 ? (
                <tr>
                  <td colSpan="10" className="py-8 text-center text-slate-500">
                    No stockout alerts found.
                  </td>
                </tr>
              ) : (
                alerts.map((a) => (
                  <tr key={a.id} className="border-b border-slate-100 hover:bg-slate-50 align-top">
                    <td className="py-3 px-4">
                      <RiskBadge level={a.risk_level} />
                    </td>
                    <td className="py-3 px-4 font-medium text-slate-900">{a.facility_name}</td>
                    <td className="py-3 px-4">
                      <div className="font-semibold text-slate-900">{a.medicine_name}</div>
                      <div className="text-xs text-slate-500">
                        {a.strength} • {a.dosage_form}
                      </div>
                    </td>
                    <td className="py-3 px-4 tabular-nums font-semibold">{a.usable_stock}</td>
                    <td className="py-3 px-4 tabular-nums">{a.forecast_daily_consumption}</td>
                    <td className="py-3 px-4 tabular-nums font-semibold">
                      {a.days_of_stock !== null ? `${a.days_of_stock} d` : "—"}
                    </td>
                    <td className="py-3 px-4 tabular-nums">{a.reorder_point}</td>
                    <td className="py-3 px-4 text-slate-700">{formatDate(a.estimated_stockout_date)}</td>
                    <td className="py-3 px-4 text-xs">
                      {a.can_procurement_arrive_in_time ? (
                        <span className="text-emerald-700 font-semibold">Yes ({a.supplier_lead_time_days}d)</span>
                      ) : (
                        <span className="text-red-700 font-semibold">No ({a.supplier_lead_time_days}d lead)</span>
                      )}
                    </td>
                    <td className="py-3 px-4">
                      <Link
                        to={`/insights?id=${encodeURIComponent(a.id)}`}
                        className="text-xs font-semibold text-teal-700 hover:underline"
                      >
                        Why?
                      </Link>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
