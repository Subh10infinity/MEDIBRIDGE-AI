import React, { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { BrainCircuit } from "lucide-react";
import RiskBadge from "../components/RiskBadge";
import { api } from "../services/api";

export default function InsightsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [insights, setInsights] = useState([]);
  const [selected, setSelected] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    setLoading(true);
    api
      .getDashboardInsights()
      .then((res) => {
        const list = res.top_insights || [];
        setInsights(list);
        const paramId = searchParams.get("id");
        const found = paramId ? list.find((i) => i.recommendation_id === paramId) : list[0];
        setSelected(found || list[0] || null);
      })
      .catch((err) => setError(err.message || "Failed to load AI decision insights."))
      .finally(() => setLoading(false));
  }, [searchParams]);

  const handleSelect = (item) => {
    setSelected(item);
    setSearchParams({ id: item.recommendation_id });
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">AI Decision Intelligence</h1>
        <p className="text-sm text-slate-600">
          Transparent, calculation-grounded explanations detailing why alerts exist, donor selection logic, rejected alternatives, and constraints.
        </p>
      </div>

      {error && (
        <div role="alert" className="p-3.5 rounded-lg bg-red-50 border border-red-200 text-red-800 text-sm">
          {error}
        </div>
      )}

      {loading ? (
        <div className="py-10 text-center text-slate-500">Generating decision explanations...</div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-5 space-y-2 max-h-[72vh] overflow-y-auto pr-1">
            {insights.map((item) => {
              const active = selected?.recommendation_id === item.recommendation_id;
              return (
                <button
                  key={item.recommendation_id}
                  type="button"
                  onClick={() => handleSelect(item)}
                  className={`w-full text-left p-4 rounded-xl border transition-colors ${
                    active
                      ? "bg-teal-50 border-teal-500 shadow-sm"
                      : "bg-white border-slate-200 hover:bg-slate-50"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2 mb-1">
                    <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                      {item.category}
                    </span>
                    <RiskBadge level={item.severity} />
                  </div>
                  <p className="text-sm font-semibold text-slate-900">{item.title}</p>
                  <p className="text-xs text-slate-600 mt-0.5">{item.medicine_label}</p>
                </button>
              );
            })}
          </div>

          <div className="lg:col-span-7">
            {selected ? (
              <article className="bg-white border border-slate-200 rounded-xl p-6 shadow-sm space-y-5">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <span className="text-xs font-semibold uppercase tracking-wider text-teal-700">
                      {selected.category}
                    </span>
                    <h2 className="text-lg font-bold text-slate-900 mt-1">{selected.title}</h2>
                    <p className="text-xs text-slate-500 mt-0.5">
                      Affected: {selected.affected_facilities.join(", ")}
                    </p>
                  </div>
                  <RiskBadge level={selected.severity} />
                </div>

                <div className="bg-slate-50 border border-slate-200 rounded-lg p-4 text-sm text-slate-800 leading-relaxed flex gap-3">
                  <BrainCircuit className="w-5 h-5 text-teal-700 shrink-0 mt-0.5" aria-hidden="true" />
                  <p>{selected.summary}</p>
                </div>

                <div>
                  <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-2">
                    Verified Calculation Inputs
                  </h3>
                  <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
                    {Object.entries(selected.calculations).map(([k, v]) => (
                      <div key={k} className="p-3 rounded-lg bg-slate-50 border border-slate-200">
                        <p className="text-[11px] text-slate-500 capitalize">
                          {k.replaceAll("_", " ")}
                        </p>
                        <p className="text-sm font-bold text-slate-900 mt-0.5 tabular-nums">
                          {v === null || v === undefined ? "—" : String(v)}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>

                <div>
                  <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-2">
                    Constraints Evaluated
                  </h3>
                  <ul className="list-disc pl-5 text-sm text-slate-700 space-y-1">
                    {selected.constraints_checked.map((c, idx) => (
                      <li key={idx}>{c}</li>
                    ))}
                  </ul>
                </div>

                {selected.rejected_alternatives.length > 0 && (
                  <div>
                    <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-2">
                      Rejected Donor Alternatives
                    </h3>
                    <ul className="list-disc pl-5 text-xs text-slate-600 space-y-1">
                      {selected.rejected_alternatives.map((r, idx) => (
                        <li key={idx}>{r}</li>
                      ))}
                    </ul>
                  </div>
                )}

                <div className="p-4 rounded-lg bg-teal-50 border border-teal-200 text-sm text-teal-900">
                  <strong>Recommended Next Action:</strong> {selected.next_action}
                </div>
              </article>
            ) : (
              <div className="bg-white border border-slate-200 rounded-xl p-8 text-center text-slate-500">
                Select an alert or recommendation to inspect its explanation.
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
