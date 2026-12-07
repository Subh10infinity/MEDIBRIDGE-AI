import React from "react";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import ExecutiveDashboard from "../src/pages/ExecutiveDashboard";
import { api } from "../src/services/api";

vi.mock("../src/services/api", () => ({
  api: {
    getDashboardInsights: vi.fn(),
    runMedicineShortageSimulation: vi.fn(),
    resetSimulation: vi.fn(),
  },
}));

describe("ExecutiveDashboard", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders dashboard metrics and recent alerts from backend response", async () => {
    api.getDashboardInsights.mockResolvedValue({
      total_facilities: 12,
      total_medicines: 24,
      total_batches: 180,
      critical_stockout_alerts: 4,
      high_risk_medicines: 7,
      expiry_risk_batches: 5,
      pending_transfer_proposals: 3,
      procurement_recommendations_count: 9,
      network_health_score: 84.5,
      risk_breakdown: { Critical: 4, High: 7, Medium: 12, Low: 90 },
      recent_alerts: [
        {
          id: "stockout-1-1",
          facility_name: "Alpha Clinic",
          medicine_name: "Amoxicillin",
          strength: "500 mg",
          usable_stock: 5,
          days_of_stock: 1.67,
          estimated_stockout_date: "2026-12-08",
          risk_level: "Critical",
        },
      ],
      top_insights: [],
    });

    render(
      <MemoryRouter>
        <ExecutiveDashboard />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("12")).toBeInTheDocument();
      expect(screen.getByText("84.5%")).toBeInTheDocument();
      expect(screen.getByText("Alpha Clinic")).toBeInTheDocument();
    });
    expect(screen.getByRole("button", { name: /run medicine x simulation/i })).toBeInTheDocument();
  });

  it("renders accessible error alert when API fails", async () => {
    api.getDashboardInsights.mockRejectedValue(new Error("Service unavailable"));

    render(
      <MemoryRouter>
        <ExecutiveDashboard />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent("Service unavailable");
    });
  });
});
