import React from "react";

export default function StatCard({ title, value, subtitle, icon: Icon, tone = "blue" }) {
  const toneClasses = {
    blue: "bg-sky-50 text-sky-700 border-sky-100",
    teal: "bg-teal-50 text-teal-700 border-teal-100",
    red: "bg-red-50 text-red-700 border-red-100",
    amber: "bg-amber-50 text-amber-700 border-amber-100",
    emerald: "bg-emerald-50 text-emerald-700 border-emerald-100",
  }[tone] || "bg-slate-50 text-slate-700 border-slate-200";

  return (
    <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm flex items-start justify-between gap-4">
      <div>
        <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">{title}</p>
        <p className="mt-2 text-2xl font-bold text-slate-900 tabular-nums">{value}</p>
        {subtitle && <p className="mt-1 text-xs text-slate-600">{subtitle}</p>}
      </div>
      {Icon && (
        <div className={`p-2.5 rounded-lg border ${toneClasses}`} aria-hidden="true">
          <Icon className="w-5 h-5" />
        </div>
      )}
    </div>
  );
}
