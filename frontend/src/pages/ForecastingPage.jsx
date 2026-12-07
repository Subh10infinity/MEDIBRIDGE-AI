import React, { useCallback, useEffect, useState } from "react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import AccessibleChartWrapper from "../components/AccessibleChartWrapper";
import StatCard from "../components/StatCard";
import { api } from "../services/api";

export default function ForecastingPage() {
  const [facilities, setFacilities] = useState([]);
  const [medicines, setMedicines] = useState([]);
  const [facilityId, setFacilityId] = useState("");
  const [medicineId, setMedicineId] = useState("");
  const [horizon, setHorizon] = useState(14);
  const [forecast, setForecast] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([api.getFacilities(), api.getMedicines()])
      .then(([facs, meds]) => {
        setFacilities(facs);
        setMedicines(meds);
        if (facs.length && meds.length) {
          setFacilityId(String(facs[0].id));
          setMedicineId(String(meds[0].id));
        }
      })
      .catch((err) => setError(err.message));
  }, []);

  const fetchForecast = useCallback(async () => {
    if (!facilityId || !medicineId) return;
    setLoading(true);
    setError("");
    try {
      const res = await api.getForecast(facilityId, medicineId, horizon);
      setForecast(res);
    } catch (err) {
      setError(err.message || "Failed to generate forecast.");
    } finally {
      setLoading(false);
    }
  }, [facilityId, medicineId, horizon]);

  useEffect(() => {
    fetchForecast();
  }, [fetchForecast]);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">AI Demand Forecasting</h1>
        <p className="text-sm text-slate-600">
          Time-series demand modeling comparing Weighted Moving Average against Scikit-learn Random Forest Regression with chronological holdout validation.
        </p>
      </div>

      <div className="bg-white border border-slate-200 rounded-xl p-4 grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div>
          <label htmlFor="fc-facility" className="block text-xs font-semibold text-slate-600 mb-1">
            Facility
          </label>
          <select
            id="fc-facility"
            value={facilityId}
            onChange={(e) => setFacilityId(e.target.value)}
            className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white"
          >
            {facilities.map((f) => (
              <option key={f.id} value={f.id}>
                {f.name}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label htmlFor="fc-medicine" className="block text-xs font-semibold text-slate-600 mb-1">
            Medicine
          </label>
          <select
            id="fc-medicine"
            value={medicineId}
            onChange={(e) => setMedicineId(e.target.value)}
            className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white"
          >
            {medicines.map((m) => (
              <option key={m.id} value={m.id}>
                {m.name} {m.strength} ({m.dosage_form})
              </option>
            ))}
          </select>
        </div>

        <div>
          <span className="block text-xs font-semibold text-slate-600 mb-1">Forecast Horizon</span>
          <div className="flex gap-2" role="group" aria-label="Forecast horizon selector">
            {[7, 14, 30].map((d) => (
              <button
                key={d}
                type="button"
                onClick={() => setHorizon(d)}
                className={`flex-1 py-2 text-sm font-semibold rounded-lg border transition-colors ${
                  horizon === d
                    ? "bg-teal-600 text-white border-teal-600"
                    : "bg-white text-slate-700 border-slate-300 hover:bg-slate-50"
                }`}
              >
                {d} Days
              </button>
            ))}
          </div>
        </div>
      </div>

      {error && (
        <div role="alert" className="p-3.5 rounded-lg bg-red-50 border border-red-200 text-red-800 text-sm">
          {error}
        </div>
      )}

      {loading && (
        <div className="py-10 text-center text-slate-500" role="status">
          Computing chronological forecast...
        </div>
      )}

      {forecast && !loading && (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <StatCard
              title="Forecast Daily Demand"
              value={`${forecast.average_daily_forecast} / day`}
              subtitle={`${forecast.horizon_days}-day total: ${forecast.total_forecast_demand} units`}
              tone="teal"
            />
            <StatCard
              title="Active Model"
              value={forecast.is_baseline_estimate ? "Baseline Estimate" : "Validated ML"}
              subtitle={forecast.model_used}
              tone="blue"
            />
            <StatCard
              title="Holdout MAE"
              value={forecast.metrics.mae !== null && forecast.metrics.mae !== undefined ? forecast.metrics.mae : "N/A"}
              subtitle={`Baseline MAE: ${forecast.metrics.baseline_mae ?? "N/A"}`}
              tone="emerald"
            />
            <StatCard
              title="Observation Window"
              value={`${forecast.data_points_count} days`}
              subtitle={forecast.metrics.wape ? `Holdout WAPE: ${forecast.metrics.wape}%` : "Chronological sample"}
              tone="amber"
            />
          </div>

          <div className="bg-sky-50 border border-sky-200 rounded-xl p-4 text-sm text-slate-800">
            <strong>Validation &amp; Uncertainty Note:</strong> {forecast.confidence_note}
          </div>

          <AccessibleChartWrapper
            title={`${forecast.medicine_name} ${forecast.strength} — ${forecast.facility_name} (${forecast.horizon_days}-Day Forecast)`}
            summary={`Historical and ${forecast.horizon_days}-day predicted demand chart. Average predicted daily consumption is ${forecast.average_daily_forecast} units/day using ${forecast.model_used}.`}
          >
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={forecast.series} margin={{ top: 10, right: 20, left: 0, bottom: 5 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="date" tick={{ fontSize: 11, fill: "#475569" }} minTickGap={24} />
                <YAxis tick={{ fontSize: 11, fill: "#475569" }} />
                <Tooltip />
                <Legend />
                <Area
                  type="monotone"
                  dataKey="upper_bound"
                  name="Upper 90% Bound"
                  stroke="none"
                  fill="#ccfbf1"
                  fillOpacity={0.6}
                />
                <Line
                  type="monotone"
                  dataKey="actual"
                  name="Actual Consumption"
                  stroke="#0f172a"
                  strokeWidth={2}
                  dot={false}
                />
                <Line
                  type="monotone"
                  dataKey="predicted"
                  name="Forecasted Demand"
                  stroke="#0d9488"
                  strokeWidth={2.5}
                  strokeDasharray="5 3"
                  dot={false}
                />
              </ComposedChart>
            </ResponsiveContainer>
          </AccessibleChartWrapper>
        </>
      )}
    </div>
  );
}
