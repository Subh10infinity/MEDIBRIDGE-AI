import React, { useEffect, useState } from "react";
import RiskBadge from "../components/RiskBadge";
import StatCard from "../components/StatCard";
import { api } from "../services/api";
import { formatCurrency, formatDate, formatNumber } from "../utils/formatters";

export default function ExpiryPage() {
  const [risks, setRisks] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .getExpiryRisks({ only_at_risk: true })
      .then(setRisks)
      .catch((err) => setError(err.message || "Failed to load expiry intelligence."))
      .finally(() => setLoading(false));
  }, []);

  const totalUnitsAtRisk = risks.reduce((sum, r) => sum + r.estimated_units_at_risk, 0);
  const totalValueAtRisk = risks.reduce((sum, r) => sum + r.potential_wastage_value, 0);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Medicine Expiry Intelligence</h1>
        <p className="text-sm text-slate-600">
          FEFO-sequenced batch expiry projection identifying units at risk of expiring before clinical consumption.
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <StatCard title="Batches Flagged" value={risks.length} tone="amber" />
        <StatCard title="Units Projected at Risk" value={formatNumber(totalUnitsAtRisk)} tone="red" />
        <StatCard title="Potential Wastage Value" value={formatCurrency(totalValueAtRisk)} tone="amber" />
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
                <th className="py-3 px-4">Medicine &amp; Batch</th>
                <th className="py-3 px-4">Expiry Date</th>
                <th className="py-3 px-4">Days Left</th>
                <th className="py-3 px-4">Batch Qty</th>
                <th className="py-3 px-4">Units at Risk</th>
                <th className="py-3 px-4">Wastage Value</th>
                <th className="py-3 px-4">Recommended Action</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr>
                  <td colSpan="9" className="py-8 text-center text-slate-500">
                    Analysing batch expiry timelines...
                  </td>
                </tr>
              ) : risks.length === 0 ? (
                <tr>
                  <td colSpan="9" className="py-8 text-center text-slate-500">
                    No batches currently at expiry risk.
                  </td>
                </tr>
              ) : (
                risks.map((r) => (
                  <tr key={r.batch_id} className="border-b border-slate-100 hover:bg-slate-50 align-top">
                    <td className="py-3 px-4">
                      <RiskBadge level={r.risk_level} />
                    </td>
                    <td className="py-3 px-4 font-medium text-slate-900">{r.facility_name}</td>
                    <td className="py-3 px-4">
                      <div className="font-semibold text-slate-900">
                        {r.medicine_name} {r.strength}
                      </div>
                      <div className="font-mono text-xs text-slate-500">{r.batch_number}</div>
                    </td>
                    <td className="py-3 px-4">{formatDate(r.expiry_date)}</td>
                    <td className="py-3 px-4 tabular-nums font-semibold">
                      {r.days_until_expiry < 0 ? "Expired" : `${r.days_until_expiry} d`}
                    </td>
                    <td className="py-3 px-4 tabular-nums">{r.available_quantity}</td>
                    <td className="py-3 px-4 tabular-nums font-bold text-red-700">
                      {r.estimated_units_at_risk}
                    </td>
                    <td className="py-3 px-4 tabular-nums">{formatCurrency(r.potential_wastage_value)}</td>
                    <td className="py-3 px-4 text-xs text-slate-700 max-w-xs">{r.recommended_action}</td>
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
