import React from "react";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import RedistributionPage from "../src/pages/RedistributionPage";
import { api } from "../src/services/api";

vi.mock("../src/hooks/useAuth", () => ({
  useAuth: () => ({
    user: { id: 1, username: "admin", role: "ADMIN", facility_id: null },
    canApproveTransfers: true,
  }),
}));

vi.mock("../src/services/api", () => ({
  api: {
    getProposals: vi.fn(),
    getFacilities: vi.fn(),
    generateRedistribution: vi.fn(),
    approveProposal: vi.fn(),
    rejectProposal: vi.fn(),
    completeProposal: vi.fn(),
  },
}));

describe("RedistributionPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    api.getFacilities.mockResolvedValue([
      { id: 1, code: "FAC-A", name: "Facility A", latitude: 12.97, longitude: 77.59, critical_alerts_count: 1 },
      { id: 2, code: "FAC-B", name: "Facility B", latitude: 13.08, longitude: 77.62, critical_alerts_count: 0 },
    ]);
    api.getProposals.mockResolvedValue([
      {
        id: 10,
        proposal_code: "TR-20261206-TEST01",
        source_facility_id: 2,
        source_facility_name: "Facility B",
        destination_facility_id: 1,
        destination_facility_name: "Facility A",
        medicine_id: 1,
        medicine_name: "Medicine X",
        strength: "500 mg",
        dosage_form: "Tablet",
        status: "PROPOSED",
        recommended_quantity: 13,
        distance_km: 12.6,
        estimated_transport_hours: 1.28,
        estimated_delivery_date: "2026-12-07",
        reason: "Critical shortage at Facility A",
        validation_summary: "Safety stock & expiry validated",
        expected_source_stock_after: 87,
        expected_destination_stock_after: 18,
        items: [],
      },
    ]);
    api.approveProposal.mockResolvedValue({ status: "APPROVED" });
  });

  it("displays transfer proposal and invokes approval endpoint", async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <RedistributionPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("TR-20261206-TEST01")).toBeInTheDocument();
      expect(screen.getByText(/13 units/i)).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: /approve/i }));

    await waitFor(() => {
      expect(api.approveProposal).toHaveBeenCalledWith(10, false);
    });
  });
});
