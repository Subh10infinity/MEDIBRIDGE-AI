import React, { useCallback, useEffect, useState } from "react";
import { Check, RefreshCw, Truck, X } from "lucide-react";
import FacilityMap from "../components/FacilityMap";
import RiskBadge from "../components/RiskBadge";
import { useAuth } from "../hooks/useAuth";
import { api } from "../services/api";
import { formatDate } from "../utils/formatters";

export default function RedistributionPage() {
  const { user, canApproveTransfers } = useAuth();
  const [proposals, setProposals] = useState([]);
  const [facilities, setFacilities] = useState([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState("");
  const [statusMessage, setStatusMessage] = useState("");

  const loadData = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [propRes, facRes] = await Promise.all([
        api.getProposals({ status: statusFilter }),
        api.getFacilities(),
      ]);
      setProposals(propRes);
      setFacilities(facRes);
    } catch (err) {
      setError(err.message || "Failed to load redistribution proposals.");
    } finally {
      setLoading(false);
    }
  }, [statusFilter]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleGenerate = async () => {
    setGenerating(true);
    setError("");
    setStatusMessage("");
    try {
      const created = await api.generateRedistribution();
      setStatusMessage(
        created.length > 0
          ? `Generated ${created.length} new validated transfer proposal(s).`
          : "No additional feasible transfer proposals needed or available."
      );
      await loadData();
    } catch (err) {
      setError(err.message || "Failed to generate redistribution proposals.");
    } finally {
      setGenerating(false);
    }
  };

  const handleAction = async (action, proposalId) => {
    setError("");
    setStatusMessage("");
    try {
      if (action === "approve") {
        await api.approveProposal(proposalId, false);
        setStatusMessage("Transfer proposal approved. Ready for dispatch completion.");
      } else if (action === "complete") {
        await api.completeProposal(proposalId);
        setStatusMessage("Transfer completed and physical batch inventories updated.");
      } else if (action === "reject") {
        await api.rejectProposal(proposalId, "Rejected by authorised personnel");
        setStatusMessage("Transfer proposal rejected.");
      }
      await loadData();
    } catch (err) {
      setError(err.message || "Action failed.");
    }
  };

  const canActOnProposal = (p) => {
    if (!canApproveTransfers) return false;
    if (user?.role === "ADMIN") return true;
    return (
      user?.facility_id === p.source_facility_id ||
      user?.facility_id === p.destination_facility_id
    );
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Smart Redistribution Centre</h1>
          <p className="text-sm text-slate-600">
            MILP-optimised donor-recipient medicine transfers enforcing safety stock, batch expiry, cold-chain, and transport-time constraints.
          </p>
        </div>
        {canApproveTransfers && (
          <button
            type="button"
            onClick={handleGenerate}
            disabled={generating}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 disabled:opacity-60 text-white text-sm font-semibold shadow-sm"
          >
            <RefreshCw className={`w-4 h-4 ${generating ? "animate-spin" : ""}`} aria-hidden="true" />
            <span>{generating ? "Optimising..." : "Run Redistribution Optimiser"}</span>
          </button>
        )}
      </div>

      {statusMessage && (
        <div role="status" aria-live="polite" className="p-3.5 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-900 text-sm">
          {statusMessage}
        </div>
      )}
      {error && (
        <div role="alert" className="p-3.5 rounded-lg bg-red-50 border border-red-200 text-red-800 text-sm">
          {error}
        </div>
      )}

      <FacilityMap facilities={facilities} proposals={proposals} />

      <div className="flex items-center justify-between gap-4">
        <h2 className="text-lg font-semibold text-slate-900">Transfer Proposals</h2>
        <div>
          <label htmlFor="tr-status-filter" className="sr-only">
            Filter proposals by status
          </label>
          <select
            id="tr-status-filter"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="px-3 py-1.5 text-sm border border-slate-300 rounded-lg bg-white"
          >
            <option value="">All Statuses</option>
            <option value="PROPOSED">Proposed</option>
            <option value="APPROVED">Approved</option>
            <option value="COMPLETED">Completed</option>
            <option value="REJECTED">Rejected</option>
          </select>
        </div>
      </div>

      {loading ? (
        <div className="py-8 text-center text-slate-500">Loading proposals...</div>
      ) : proposals.length === 0 ? (
        <div className="bg-white border border-slate-200 rounded-xl p-8 text-center text-slate-500">
          No transfer proposals found for the selected filter.
        </div>
      ) : (
        <div className="space-y-4">
          {proposals.map((p) => (
            <article
              key={p.id}
              className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm space-y-3"
            >
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2.5">
                    <span className="font-mono text-xs font-semibold text-slate-600">
                      {p.proposal_code}
                    </span>
                    <RiskBadge level={p.status} />
                  </div>
                  <h3 className="mt-1 text-base font-bold text-slate-900">
                    {p.medicine_name} {p.strength} ({p.dosage_form}) —{" "}
                    <span className="text-teal-700">{p.recommended_quantity} units</span>
                  </h3>
                  <p className="text-sm text-slate-700 mt-0.5">
                    <strong>Donor:</strong> {p.source_facility_name} →{" "}
                    <strong>Recipient:</strong> {p.destination_facility_name}
                  </p>
                </div>

                {canActOnProposal(p) && (
                  <div className="flex flex-wrap items-center gap-2">
                    {p.status === "PROPOSED" && (
                      <>
                        <button
                          type="button"
                          onClick={() => handleAction("approve", p.id)}
                          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold"
                        >
                          <Check className="w-3.5 h-3.5" aria-hidden="true" />
                          <span>Approve</span>
                        </button>
                        <button
                          type="button"
                          onClick={() => handleAction("reject", p.id)}
                          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-red-300 text-red-700 hover:bg-red-50 text-xs font-semibold"
                        >
                          <X className="w-3.5 h-3.5" aria-hidden="true" />
                          <span>Reject</span>
                        </button>
                      </>
                    )}
                    {p.status === "APPROVED" && (
                      <button
                        type="button"
                        onClick={() => handleAction("complete", p.id)}
                        className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-sky-700 hover:bg-sky-800 text-white text-xs font-semibold"
                      >
                        <Truck className="w-3.5 h-3.5" aria-hidden="true" />
                        <span>Mark Delivered &amp; Update Stock</span>
                      </button>
                    )}
                  </div>
                )}
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs bg-slate-50 p-3 rounded-lg border border-slate-100">
                <div>
                  <span className="text-slate-500">Distance &amp; ETA:</span>{" "}
                  <strong className="text-slate-900">
                    {p.distance_km} km ({p.estimated_transport_hours} hrs)
                  </strong>
                </div>
                <div>
                  <span className="text-slate-500">Est. Delivery:</span>{" "}
                  <strong className="text-slate-900">{formatDate(p.estimated_delivery_date)}</strong>
                </div>
                <div>
                  <span className="text-slate-500">Donor Stock After:</span>{" "}
                  <strong className="text-slate-900">{p.expected_source_stock_after} u</strong>
                </div>
                <div>
                  <span className="text-slate-500">Recipient Stock After:</span>{" "}
                  <strong className="text-slate-900">{p.expected_destination_stock_after} u</strong>
                </div>
              </div>

              <p className="text-xs text-slate-700">{p.reason}</p>
              <p className="text-xs text-teal-800 bg-teal-50 px-3 py-2 rounded-lg border border-teal-100">
                <strong>Constraint Validation:</strong> {p.validation_summary}
              </p>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
