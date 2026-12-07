import React, { useMemo } from "react";

/**
 * Interactive SVG coordinate network visualization of healthcare facilities
 * and active redistribution transfer routes using facility latitude/longitude.
 */
export default function FacilityMap({ facilities = [], proposals = [] }) {
  const { points, routes } = useMemo(() => {
    if (!facilities.length) return { points: [], routes: [] };
    const lats = facilities.map((f) => f.latitude);
    const lons = facilities.map((f) => f.longitude);
    const minLat = Math.min(...lats);
    const maxLat = Math.max(...lats);
    const minLon = Math.min(...lons);
    const maxLon = Math.max(...lons);
    const latSpan = Math.max(0.05, maxLat - minLat);
    const lonSpan = Math.max(0.05, maxLon - minLon);

    const padX = 56;
    const padY = 44;
    const width = 680;
    const height = 340;

    const mapPoint = (f) => {
      const x = padX + ((f.longitude - minLon) / lonSpan) * (width - padX * 2);
      const y = height - padY - ((f.latitude - minLat) / latSpan) * (height - padY * 2);
      return { ...f, x, y };
    };

    const pts = facilities.map(mapPoint);
    const byId = Object.fromEntries(pts.map((p) => [p.id, p]));

    const rts = proposals
      .filter((p) => p.status !== "REJECTED")
      .map((p) => {
        const src = byId[p.source_facility_id];
        const dst = byId[p.destination_facility_id];
        if (!src || !dst) return null;
        return { ...p, src, dst };
      })
      .filter(Boolean);

    return { points: pts, routes: rts };
  }, [facilities, proposals]);

  return (
    <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <div>
          <h2 className="text-base font-semibold text-slate-900">
            Regional Facility Network &amp; Transfer Routes
          </h2>
          <p className="text-xs text-slate-600">
            Coordinate projection of simulated facilities and active donor-to-recipient medicine flows.
          </p>
        </div>
        <div className="flex items-center gap-4 text-xs text-slate-600">
          <span className="inline-flex items-center gap-1.5">
            <span className="w-3 h-3 rounded-full bg-red-600 inline-block" aria-hidden="true" />
            At-Risk Facility
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="w-3 h-3 rounded-full bg-teal-600 inline-block" aria-hidden="true" />
            Healthy / Donor
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="w-5 h-0.5 bg-sky-600 inline-block" aria-hidden="true" />
            Transfer Route
          </span>
        </div>
      </div>

      <div className="overflow-x-auto">
        <svg
          viewBox="0 0 680 340"
          className="w-full h-72 bg-slate-950 rounded-lg border border-slate-800"
          role="img"
          aria-label={`Network coordinate map showing ${points.length} facilities and ${routes.length} active transfer routes`}
        >
          <defs>
            <marker
              id="arrow-route"
              viewBox="0 0 10 10"
              refX="8"
              refY="5"
              markerWidth="6"
              markerHeight="6"
              orient="auto-start-reverse"
            >
              <path d="M 0 1 L 10 5 L 0 9 z" fill="#38bdf8" />
            </marker>
          </defs>

          {/* Subtle grid */}
          {[85, 170, 255].map((y) => (
            <line key={y} x1="0" y1={y} x2="680" y2={y} stroke="#1e293b" strokeWidth="1" />
          ))}
          {[170, 340, 510].map((x) => (
            <line key={x} x1={x} y1="0" x2={x} y2="340" stroke="#1e293b" strokeWidth="1" />
          ))}

          {/* Transfer routes */}
          {routes.map((r) => {
            const mx = (r.src.x + r.dst.x) / 2;
            const my = (r.src.y + r.dst.y) / 2 - 8;
            return (
              <g key={r.id}>
                <line
                  x1={r.src.x}
                  y1={r.src.y}
                  x2={r.dst.x}
                  y2={r.dst.y}
                  stroke={r.status === "COMPLETED" ? "#10b981" : "#38bdf8"}
                  strokeWidth="2.5"
                  strokeDasharray={r.status === "PROPOSED" ? "6 4" : undefined}
                  markerEnd="url(#arrow-route)"
                />
                <rect
                  x={mx - 22}
                  y={my - 9}
                  width="44"
                  height="16"
                  rx="4"
                  fill="#0f172a"
                  stroke="#38bdf8"
                  strokeWidth="1"
                />
                <text
                  x={mx}
                  y={my + 2}
                  textAnchor="middle"
                  fill="#e0f2fe"
                  fontSize="9"
                  fontWeight="600"
                >
                  {r.recommended_quantity} u
                </text>
              </g>
            );
          })}

          {/* Facility nodes */}
          {points.map((pt) => {
            const isRisk = pt.critical_alerts_count > 0;
            return (
              <g key={pt.id}>
                <circle
                  cx={pt.x}
                  cy={pt.y}
                  r={isRisk ? 8 : 6.5}
                  fill={isRisk ? "#ef4444" : "#14b8a6"}
                  stroke="#f8fafc"
                  strokeWidth="2"
                />
                <text
                  x={pt.x}
                  y={pt.y + 18}
                  textAnchor="middle"
                  fill="#cbd5e1"
                  fontSize="9.5"
                  fontWeight="500"
                >
                  {pt.code}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
}
