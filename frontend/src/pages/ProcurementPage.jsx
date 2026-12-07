import React, { useEffect, useState } from "react";
import RiskBadge from "../components/RiskBadge";
import StatCard from "../components/StatCard";
import { api } from "../services/api";
import { formatCurrency, formatDate, formatNumber } from "../utils/formatters";

export default function ProcurementPage() {
  const [recs, setRecs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .getProcurement()
      .then(setRecs)
      .catch((err) => setError(err.message || "Failed to load procurement recommendations."))
      .finally(() => setLoading(false));
  }, []);

  const totalCost = recs.reduce((acc, r) => acc + r.estimated_cost, 0);
  const urgentCount = recs.filter((r) => r.priority === "Urgent").length;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Intelligent Procurement Planner</h1>
        <p className="text-sm text-slate-600">
          Net replenishment recommendations subtracting confirmed incoming transfers and pending purchase orders to eliminate duplicate procurement.
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <StatCard title="Recommended Orders" value={recs.length} tone="blue" />
        <StatCard title="Urgent Orders" value={urgentCount} tone="red" />
        <StatCard title="Estimated Order Value" value={formatCurrency(totalCost)} tone="teal" />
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
                <th className="py-3 px-4">Priority</th>
                <th className="py-3 px-4">Facility</th>
                <th className="py-3 px-4">Medicine</th>
                <th className="py-3 px-4">Usable</th>
                <th className="py-3 px-4">Incoming (PO / Tr)</th>
                <th className="py-3 px-4">Horizon Req</th>
                <th className="py-3 px-4">Order Qty</th>
                <th className="py-3 px-4">Order By</th>
                <th className="py-3 px-4">Est. Cost</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr>
                  <td colSpan="9" className="py-8 text-center text-slate-500">
                    Calculating net procurement plan...
                  </td>
                </tr>
              ) : recs.length === 0 ? (
                <tr>
                  <td colSpan="9" className="py-8 text-center text-slate-500">
                    All facilities are sufficiently stocked for their planning horizons.
                  </td>
                </tr>
              ) : (
                recs.map((r) => (
                  <tr key={r.id} className="border-b border-slate-100 hover:bg-slate-50">
                    <td className="py-3 px-4">
                      <RiskBadge level={r.priority} />
                    </td>
                    <td className="py-3 px-4 font-medium text-slate-900">{r.facility_name}</td>
                    <td className="py-3 px-4">
                      <div className="font-semibold text-slate-900">{r.medicine_name}</div>
                      <div className="text-xs text-slate-500">
                        {r.strength} • Lead {r.supplier_lead_time_days}d
                      </div>
                    </td>
                    <td className="py-3 px-4 tabular-nums">{r.current_usable_stock}</td>
                    <td className="py-3 px-4 tabular-nums text-xs text-slate-600">
                      PO: {r.pending_po_quantity} / Tr: {r.confirmed_incoming_transfer}
                    </td>
                    <td className="py-3 px-4 tabular-nums">{r.forecasted_requirement}</td>
                    <td className="py-3 px-4 tabular-nums font-bold text-teal-800">
                      {formatNumber(r.recommended_quantity)}
                    </td>
                    <td className="py-3 px-4">{formatDate(r.suggested_procurement_date)}</td>
                    <td className="py-3 px-4 tabular-nums">{formatCurrency(r.estimated_cost)}</td>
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
