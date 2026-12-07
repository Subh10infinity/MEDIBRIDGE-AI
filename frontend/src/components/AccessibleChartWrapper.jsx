import React from "react";

export default function AccessibleChartWrapper({ title, summary, children }) {
  return (
    <section
      className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm"
      aria-label={title}
    >
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 mb-4">
        <h2 className="text-base font-semibold text-slate-900">{title}</h2>
        <span className="text-xs text-slate-500 bg-slate-100 px-2.5 py-1 rounded-full">
          Simulated Telemetry
        </span>
      </div>
      <div className="w-full h-72" role="img" aria-label={summary}>
        {children}
      </div>
      <p className="mt-3 text-xs text-slate-600 border-t border-slate-100 pt-2">{summary}</p>
    </section>
  );
}
