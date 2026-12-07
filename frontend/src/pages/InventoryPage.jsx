import React, { useCallback, useEffect, useState } from "react";
import { Boxes, MinusCircle, Plus, Search } from "lucide-react";
import Modal from "../components/Modal";
import RiskBadge from "../components/RiskBadge";
import { useAuth } from "../hooks/useAuth";
import { api } from "../services/api";
import { formatDate, formatNumber } from "../utils/formatters";

export default function InventoryPage() {
  const { user, canModifyFacility } = useAuth();
  const [items, setItems] = useState([]);
  const [facilities, setFacilities] = useState([]);
  const [medicines, setMedicines] = useState([]);
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [statusMessage, setStatusMessage] = useState("");

  // Filters
  const [search, setSearch] = useState("");
  const [facilityFilter, setFacilityFilter] = useState("");
  const [expiringFilter, setExpiringFilter] = useState("");
  const [sortBy, setSortBy] = useState("medicine_name");

  // Modals
  const [selectedItem, setSelectedItem] = useState(null);
  const [batches, setBatches] = useState([]);
  const [showAddModal, setShowAddModal] = useState(false);
  const [showConsumeModal, setShowConsumeModal] = useState(false);

  const [addForm, setAddForm] = useState({
    facility_id: "",
    medicine_id: "",
    batch_number: "",
    quantity: "",
    manufacturing_date: "",
    expiry_date: "",
  });
  const [consumeForm, setConsumeForm] = useState({
    facility_id: "",
    medicine_id: "",
    quantity: "",
    notes: "",
  });

  const loadData = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [invRes, facRes, medRes, histRes] = await Promise.all([
        api.getInventory({
          facility_id: facilityFilter,
          search,
          expiring_within_days: expiringFilter,
          sort_by: sortBy,
          limit: 200,
        }),
        api.getFacilities(),
        api.getMedicines(),
        api.getInventoryHistory({ facility_id: facilityFilter, limit: 25 }),
      ]);
      setItems(invRes.items || []);
      setFacilities(facRes || []);
      setMedicines(medRes || []);
      setHistory(histRes || []);
    } catch (err) {
      setError(err.message || "Failed to load inventory.");
    } finally {
      setLoading(false);
    }
  }, [facilityFilter, search, expiringFilter, sortBy]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const openBatches = async (item) => {
    setSelectedItem(item);
    setBatches([]);
    try {
      const data = await api.getBatches(item.id);
      setBatches(data);
    } catch (err) {
      setError(err.message || "Failed to load batch details.");
    }
  };

  const handleCreateBatch = async (e) => {
    e.preventDefault();
    setError("");
    setStatusMessage("");
    if (!addForm.facility_id || !addForm.medicine_id || !addForm.batch_number || !addForm.quantity) {
      setError("All required batch fields must be provided.");
      return;
    }
    try {
      await api.createBatch({
        facility_id: Number(addForm.facility_id),
        medicine_id: Number(addForm.medicine_id),
        batch_number: addForm.batch_number.trim(),
        quantity: Number(addForm.quantity),
        manufacturing_date: addForm.manufacturing_date,
        expiry_date: addForm.expiry_date,
      });
      setShowAddModal(false);
      setAddForm({
        facility_id: "",
        medicine_id: "",
        batch_number: "",
        quantity: "",
        manufacturing_date: "",
        expiry_date: "",
      });
      setStatusMessage("Inventory batch added successfully.");
      await loadData();
    } catch (err) {
      setError(err.message || "Failed to add batch.");
    }
  };

  const handleConsume = async (e) => {
    e.preventDefault();
    setError("");
    setStatusMessage("");
    if (!consumeForm.facility_id || !consumeForm.medicine_id || !consumeForm.quantity) {
      setError("Facility, medicine, and positive quantity are required.");
      return;
    }
    try {
      const res = await api.consumeInventory({
        facility_id: Number(consumeForm.facility_id),
        medicine_id: Number(consumeForm.medicine_id),
        quantity: Number(consumeForm.quantity),
        notes: consumeForm.notes,
      });
      setShowConsumeModal(false);
      setConsumeForm({ facility_id: "", medicine_id: "", quantity: "", notes: "" });
      setStatusMessage(
        `Recorded FEFO consumption of ${res.quantity_consumed} units across ${res.fefo_allocations.length} batch(es).`
      );
      await loadData();
    } catch (err) {
      setError(err.message || "Failed to record consumption.");
    }
  };

  const handleUpdateBatchQty = async (batchId, newQty) => {
    try {
      await api.updateBatch(batchId, { available_quantity: Number(newQty) });
      setStatusMessage("Batch quantity updated.");
      if (selectedItem) {
        const updated = await api.getBatches(selectedItem.id);
        setBatches(updated);
      }
      await loadData();
    } catch (err) {
      setError(err.message || "Failed to update batch.");
    }
  };

  const defaultFacId = user?.facility_id ? String(user.facility_id) : "";

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Inventory Management (FEFO)</h1>
          <p className="text-sm text-slate-600">
            Batch-level multi-facility stock separated by medicine strength and dosage form.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => {
              setAddForm((f) => ({ ...f, facility_id: defaultFacId }));
              setShowAddModal(true);
            }}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-sm font-semibold shadow-sm"
          >
            <Plus className="w-4 h-4" aria-hidden="true" />
            <span>Add Batch</span>
          </button>
          <button
            type="button"
            onClick={() => {
              setConsumeForm((f) => ({ ...f, facility_id: defaultFacId }));
              setShowConsumeModal(true);
            }}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-sky-700 hover:bg-sky-800 text-white text-sm font-semibold shadow-sm"
          >
            <MinusCircle className="w-4 h-4" aria-hidden="true" />
            <span>Record Consumption</span>
          </button>
        </div>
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

      {/* Filter Bar */}
      <div className="bg-white border border-slate-200 rounded-xl p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div>
          <label htmlFor="inv-search" className="block text-xs font-semibold text-slate-600 mb-1">
            Search Medicine or Facility
          </label>
          <div className="relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" aria-hidden="true" />
            <input
              id="inv-search"
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="e.g. Amoxicillin, Insulin..."
              className="w-full pl-9 pr-3 py-2 text-sm border border-slate-300 rounded-lg"
            />
          </div>
        </div>

        <div>
          <label htmlFor="inv-facility" className="block text-xs font-semibold text-slate-600 mb-1">
            Filter by Facility
          </label>
          <select
            id="inv-facility"
            value={facilityFilter}
            onChange={(e) => setFacilityFilter(e.target.value)}
            className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white"
          >
            <option value="">All Facilities</option>
            {facilities.map((f) => (
              <option key={f.id} value={f.id}>
                {f.name}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label htmlFor="inv-expiry" className="block text-xs font-semibold text-slate-600 mb-1">
            Expiring Within
          </label>
          <select
            id="inv-expiry"
            value={expiringFilter}
            onChange={(e) => setExpiringFilter(e.target.value)}
            className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white"
          >
            <option value="">Any Expiry Date</option>
            <option value="30">Within 30 days</option>
            <option value="60">Within 60 days</option>
            <option value="90">Within 90 days</option>
          </select>
        </div>

        <div>
          <label htmlFor="inv-sort" className="block text-xs font-semibold text-slate-600 mb-1">
            Sort By
          </label>
          <select
            id="inv-sort"
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value)}
            className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white"
          >
            <option value="medicine_name">Medicine Name (A–Z)</option>
            <option value="facility_name">Facility Name (A–Z)</option>
            <option value="usable_quantity">Usable Quantity</option>
            <option value="nearest_expiry_date">Nearest Expiry (FEFO)</option>
          </select>
        </div>
      </div>

      {/* Inventory Table */}
      <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-600">
              <tr>
                <th className="py-3 px-4">Facility</th>
                <th className="py-3 px-4">Medicine &amp; Strength</th>
                <th className="py-3 px-4">Form</th>
                <th className="py-3 px-4">Storage</th>
                <th className="py-3 px-4">Usable Qty</th>
                <th className="py-3 px-4">Safety Stock</th>
                <th className="py-3 px-4">Nearest Expiry</th>
                <th className="py-3 px-4">Batches</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr>
                  <td colSpan="8" className="py-8 text-center text-slate-500">
                    Loading inventory...
                  </td>
                </tr>
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan="8" className="py-8 text-center text-slate-500">
                    No inventory records match the selected filters.
                  </td>
                </tr>
              ) : (
                items.map((item) => (
                  <tr key={item.id} className="border-b border-slate-100 hover:bg-slate-50">
                    <td className="py-3 px-4 font-medium text-slate-900">{item.facility_name}</td>
                    <td className="py-3 px-4">
                      <span className="font-semibold text-slate-900">{item.medicine_name}</span>{" "}
                      <span className="text-xs text-slate-600">{item.strength}</span>
                    </td>
                    <td className="py-3 px-4 text-slate-700">{item.dosage_form}</td>
                    <td className="py-3 px-4 text-xs text-slate-600">{item.storage_requirement}</td>
                    <td className="py-3 px-4 font-semibold tabular-nums">
                      {formatNumber(item.usable_quantity)} {item.unit_of_measurement}
                    </td>
                    <td className="py-3 px-4 tabular-nums text-slate-600">{item.safety_stock}</td>
                    <td className="py-3 px-4 text-slate-700">{formatDate(item.nearest_expiry_date)}</td>
                    <td className="py-3 px-4">
                      <button
                        type="button"
                        onClick={() => openBatches(item)}
                        className="inline-flex items-center gap-1 text-xs font-semibold text-teal-700 hover:text-teal-900 hover:underline"
                      >
                        <Boxes className="w-3.5 h-3.5" aria-hidden="true" />
                        <span>{item.batch_count} batch(es)</span>
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Recent Consumption History */}
      <section className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
        <h2 className="text-base font-semibold text-slate-900 mb-3">Recent Consumption History</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead>
              <tr className="border-b border-slate-200 text-slate-500 uppercase">
                <th className="py-2 pr-3">Date</th>
                <th className="py-2 pr-3">Facility</th>
                <th className="py-2 pr-3">Medicine</th>
                <th className="py-2 pr-3">Quantity</th>
                <th className="py-2">Notes</th>
              </tr>
            </thead>
            <tbody>
              {history.slice(0, 10).map((h) => (
                <tr key={h.id} className="border-b border-slate-100">
                  <td className="py-2 pr-3">{formatDate(h.consumption_date)}</td>
                  <td className="py-2 pr-3 font-medium text-slate-900">{h.facility_name}</td>
                  <td className="py-2 pr-3">
                    {h.medicine_name} {h.strength}
                  </td>
                  <td className="py-2 pr-3 font-semibold tabular-nums">{h.quantity_consumed}</td>
                  <td className="py-2 text-slate-600">{h.notes || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* Batch Detail Modal */}
      <Modal
        isOpen={Boolean(selectedItem)}
        onClose={() => setSelectedItem(null)}
        title={
          selectedItem
            ? `FEFO Batches: ${selectedItem.medicine_name} ${selectedItem.strength} — ${selectedItem.facility_name}`
            : "Batches"
        }
      >
        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead>
              <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                <th className="py-2 pr-3">Batch #</th>
                <th className="py-2 pr-3">Available</th>
                <th className="py-2 pr-3">Expiry</th>
                <th className="py-2 pr-3">Days Left</th>
                <th className="py-2 pr-3">Status</th>
                <th className="py-2">Adjust</th>
              </tr>
            </thead>
            <tbody>
              {batches.map((b) => (
                <tr key={b.id} className="border-b border-slate-100">
                  <td className="py-2.5 pr-3 font-mono text-xs font-semibold">{b.batch_number}</td>
                  <td className="py-2.5 pr-3 tabular-nums">{b.available_quantity}</td>
                  <td className="py-2.5 pr-3">{formatDate(b.expiry_date)}</td>
                  <td className="py-2.5 pr-3 tabular-nums">{b.days_until_expiry} d</td>
                  <td className="py-2.5 pr-3">
                    <RiskBadge level={b.status === "EXPIRED" ? "Critical" : b.status === "ACTIVE" ? "Low" : "Medium"} />
                  </td>
                  <td className="py-2.5">
                    {canModifyFacility(b.facility_id) ? (
                      <button
                        type="button"
                        onClick={() => handleUpdateBatchQty(b.id, b.available_quantity + 10)}
                        className="text-xs px-2 py-1 rounded border border-slate-300 hover:bg-slate-50 font-medium"
                      >
                        +10 units
                      </button>
                    ) : (
                      <span className="text-xs text-slate-400">Read-only</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Modal>

      {/* Add Batch Modal */}
      <Modal isOpen={showAddModal} onClose={() => setShowAddModal(false)} title="Add Inventory Batch">
        <form onSubmit={handleCreateBatch} className="space-y-4">
          <div>
            <label htmlFor="add-fac" className="block text-sm font-medium text-slate-700">
              Facility
            </label>
            <select
              id="add-fac"
              required
              value={addForm.facility_id}
              onChange={(e) => setAddForm({ ...addForm, facility_id: e.target.value })}
              className="mt-1 w-full px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white"
            >
              <option value="">Select facility...</option>
              {facilities.map((f) => (
                <option key={f.id} value={f.id}>
                  {f.name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="add-med" className="block text-sm font-medium text-slate-700">
              Medicine SKU
            </label>
            <select
              id="add-med"
              required
              value={addForm.medicine_id}
              onChange={(e) => setAddForm({ ...addForm, medicine_id: e.target.value })}
              className="mt-1 w-full px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white"
            >
              <option value="">Select medicine...</option>
              {medicines.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.name} {m.strength} ({m.dosage_form})
                </option>
              ))}
            </select>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label htmlFor="add-batch" className="block text-sm font-medium text-slate-700">
                Batch Number
              </label>
              <input
                id="add-batch"
                type="text"
                required
                value={addForm.batch_number}
                onChange={(e) => setAddForm({ ...addForm, batch_number: e.target.value })}
                className="mt-1 w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
                placeholder="e.g. BATCH-2026-99"
              />
            </div>
            <div>
              <label htmlFor="add-qty" className="block text-sm font-medium text-slate-700">
                Quantity
              </label>
              <input
                id="add-qty"
                type="number"
                min="1"
                required
                value={addForm.quantity}
                onChange={(e) => setAddForm({ ...addForm, quantity: e.target.value })}
                className="mt-1 w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
              />
            </div>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label htmlFor="add-mfg" className="block text-sm font-medium text-slate-700">
                Manufacturing Date
              </label>
              <input
                id="add-mfg"
                type="date"
                required
                value={addForm.manufacturing_date}
                onChange={(e) => setAddForm({ ...addForm, manufacturing_date: e.target.value })}
                className="mt-1 w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
              />
            </div>
            <div>
              <label htmlFor="add-exp" className="block text-sm font-medium text-slate-700">
                Expiry Date
              </label>
              <input
                id="add-exp"
                type="date"
                required
                value={addForm.expiry_date}
                onChange={(e) => setAddForm({ ...addForm, expiry_date: e.target.value })}
                className="mt-1 w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
              />
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setShowAddModal(false)}
              className="px-4 py-2 rounded-lg border border-slate-300 text-sm font-medium"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-sm font-semibold"
            >
              Save Batch
            </button>
          </div>
        </form>
      </Modal>

      {/* Consume Inventory Modal */}
      <Modal
        isOpen={showConsumeModal}
        onClose={() => setShowConsumeModal(false)}
        title="Record Medicine Consumption (FEFO)"
      >
        <form onSubmit={handleConsume} className="space-y-4">
          <div>
            <label htmlFor="con-fac" className="block text-sm font-medium text-slate-700">
              Facility
            </label>
            <select
              id="con-fac"
              required
              value={consumeForm.facility_id}
              onChange={(e) => setConsumeForm({ ...consumeForm, facility_id: e.target.value })}
              className="mt-1 w-full px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white"
            >
              <option value="">Select facility...</option>
              {facilities.map((f) => (
                <option key={f.id} value={f.id}>
                  {f.name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="con-med" className="block text-sm font-medium text-slate-700">
              Medicine
            </label>
            <select
              id="con-med"
              required
              value={consumeForm.medicine_id}
              onChange={(e) => setConsumeForm({ ...consumeForm, medicine_id: e.target.value })}
              className="mt-1 w-full px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white"
            >
              <option value="">Select medicine...</option>
              {medicines.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.name} {m.strength} ({m.dosage_form})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="con-qty" className="block text-sm font-medium text-slate-700">
              Quantity Consumed
            </label>
            <input
              id="con-qty"
              type="number"
              min="1"
              required
              value={consumeForm.quantity}
              onChange={(e) => setConsumeForm({ ...consumeForm, quantity: e.target.value })}
              className="mt-1 w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
            />
          </div>
          <div>
            <label htmlFor="con-notes" className="block text-sm font-medium text-slate-700">
              Clinical Notes (optional)
            </label>
            <input
              id="con-notes"
              type="text"
              value={consumeForm.notes}
              onChange={(e) => setConsumeForm({ ...consumeForm, notes: e.target.value })}
              className="mt-1 w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
              placeholder="e.g. Inpatient ward dispensing"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setShowConsumeModal(false)}
              className="px-4 py-2 rounded-lg border border-slate-300 text-sm font-medium"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="px-4 py-2 rounded-lg bg-sky-700 hover:bg-sky-800 text-white text-sm font-semibold"
            >
              Confirm FEFO Deduction
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
