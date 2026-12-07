const API_BASE = import.meta.env.VITE_API_BASE_URL || "";

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

async function request(path, options = {}) {
  const token = localStorage.getItem("medibridge_token");
  const headers = {
    "Content-Type": "application/json",
    ...(options.headers || {}),
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const contentType = res.headers.get("content-type") || "";
      if (contentType.includes("application/json")) {
        const errBody = await res.json();
        if (typeof errBody.detail === "string") {
          detail = errBody.detail;
        } else if (Array.isArray(errBody.detail)) {
          detail = errBody.detail.map((e) => e.msg || JSON.stringify(e)).join("; ");
        }
      } else if (res.status >= 500) {
        detail = "Backend API server is unreachable (port 8000). Ensure the FastAPI server is running.";
      }
    } catch {
      // ignore json parse error
    }
    throw new ApiError(detail, res.status);
  }

  return res.json();
}

export const api = {
  login: (username, password) =>
    request("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),
  register: (payload) =>
    request("/api/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  me: () => request("/api/auth/me"),

  getFacilities: () => request("/api/facilities"),
  getMedicines: () => request("/api/facilities/medicines"),
  getFacility: (id) => request(`/api/facilities/${id}`),

  getInventory: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
    });
    return request(`/api/inventory?${qs.toString()}`);
  },
  createBatch: (payload) =>
    request("/api/inventory", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateBatch: (batchId, payload) =>
    request(`/api/inventory/${batchId}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  consumeInventory: (payload) =>
    request("/api/inventory/consume", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getBatches: (itemId) => request(`/api/inventory/${itemId}/batches`),
  getInventoryHistory: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
    });
    return request(`/api/inventory/history?${qs.toString()}`);
  },

  getForecast: (facilityId, medicineId, horizonDays = 14) =>
    request(`/api/forecast/${facilityId}/${medicineId}?horizon_days=${horizonDays}`),

  getStockoutAlerts: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
    });
    return request(`/api/stockout/alerts?${qs.toString()}`);
  },

  getExpiryRisks: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
    });
    return request(`/api/expiry/risks?${qs.toString()}`);
  },

  generateRedistribution: (medicineId = null) =>
    request(
      medicineId
        ? `/api/redistribution/generate?medicine_id=${medicineId}`
        : "/api/redistribution/generate",
      { method: "POST" }
    ),
  getProposals: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
    });
    return request(`/api/redistribution/proposals?${qs.toString()}`);
  },
  approveProposal: (id, completeImmediately = false) =>
    request(`/api/redistribution/${id}/approve?complete_immediately=${completeImmediately}`, {
      method: "POST",
    }),
  completeProposal: (id) =>
    request(`/api/redistribution/${id}/complete`, { method: "POST" }),
  rejectProposal: (id, reason = "") =>
    request(`/api/redistribution/${id}/reject`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),

  getProcurement: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
    });
    return request(`/api/procurement/recommendations?${qs.toString()}`);
  },

  getDashboardInsights: () => request("/api/insights/dashboard"),
  getInsightDetail: (id) => request(`/api/insights/${encodeURIComponent(id)}`),

  runMedicineShortageSimulation: () =>
    request("/api/simulation/medicine-shortage", { method: "POST" }),
  resetSimulation: () =>
    request("/api/simulation/reset", { method: "POST" }),
};
