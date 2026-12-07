import React from "react";
import { AlertOctagon, AlertTriangle, CheckCircle2, Info } from "lucide-react";

const STYLES = {
  Critical: {
    cls: "bg-red-50 text-red-800 border-red-300",
    Icon: AlertOctagon,
    label: "Critical",
  },
  Urgent: {
    cls: "bg-red-50 text-red-800 border-red-300",
    Icon: AlertOctagon,
    label: "Urgent",
  },
  High: {
    cls: "bg-amber-50 text-amber-900 border-amber-300",
    Icon: AlertTriangle,
    label: "High",
  },
  Medium: {
    cls: "bg-sky-50 text-sky-900 border-sky-300",
    Icon: Info,
    label: "Medium",
  },
  Standard: {
    cls: "bg-sky-50 text-sky-900 border-sky-300",
    Icon: Info,
    label: "Standard",
  },
  Low: {
    cls: "bg-emerald-50 text-emerald-900 border-emerald-300",
    Icon: CheckCircle2,
    label: "Low",
  },
  PROPOSED: {
    cls: "bg-sky-50 text-sky-900 border-sky-300",
    Icon: Info,
    label: "Proposed",
  },
  APPROVED: {
    cls: "bg-teal-50 text-teal-900 border-teal-300",
    Icon: CheckCircle2,
    label: "Approved",
  },
  IN_TRANSIT: {
    cls: "bg-indigo-50 text-indigo-900 border-indigo-300",
    Icon: Info,
    label: "In Transit",
  },
  COMPLETED: {
    cls: "bg-emerald-50 text-emerald-900 border-emerald-300",
    Icon: CheckCircle2,
    label: "Completed",
  },
  REJECTED: {
    cls: "bg-slate-100 text-slate-700 border-slate-300",
    Icon: AlertTriangle,
    label: "Rejected",
  },
};

export default function RiskBadge({ level }) {
  const cfg = STYLES[level] || {
    cls: "bg-slate-100 text-slate-800 border-slate-300",
    Icon: Info,
    label: level || "Unknown",
  };
  const Icon = cfg.Icon;

  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold border ${cfg.cls}`}
    >
      <Icon className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
      <span>{cfg.label}</span>
    </span>
  );
}
