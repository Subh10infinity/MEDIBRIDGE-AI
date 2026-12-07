import React from "react";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import InventoryPage from "../src/pages/InventoryPage";
import { api } from "../src/services/api";

vi.mock("../src/hooks/useAuth", () => ({
  useAuth: () => ({
    user: { id: 1, username: "admin", role: "ADMIN", facility_id: null },
    canModifyFacility: () => true,
  }),
}));

vi.mock("../src/services/api", () => ({
  api: {
    getInventory: vi.fn(),
    getFacilities: vi.fn(),
    getMedicines: vi.fn(),
    getInventoryHistory: vi.fn(),
    getBatches: vi.fn(),
    createBatch: vi.fn(),
    consumeInventory: vi.fn(),
    updateBatch: vi.fn(),
  },
}));

describe("InventoryPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    api.getFacilities.mockResolvedValue([{ id: 1, name: "Metro General" }]);
    api.getMedicines.mockResolvedValue([
      { id: 1, name: "Amoxicillin", strength: "500 mg", dosage_form: "Capsule" },
    ]);
    api.getInventoryHistory.mockResolvedValue([]);
    api.getInventory.mockResolvedValue({
      items: [
        {
          id: "1-1",
          facility_id: 1,
          facility_name: "Metro General",
          medicine_id: 1,
          medicine_name: "Amoxicillin",
          strength: "500 mg",
          dosage_form: "Capsule",
          unit_of_measurement: "capsule",
          storage_requirement: "Room Temperature",
          usable_quantity: 120,
          safety_stock: 20,
          nearest_expiry_date: "2027-06-01",
          batch_count: 2,
        },
      ],
      total: 1,
    });
  });

  it("filters inventory by search query and provides accessible labels", async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <InventoryPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("Amoxicillin")).toBeInTheDocument();
    });

    const searchInput = screen.getByLabelText(/search medicine or facility/i);
    await user.type(searchInput, "Insulin");

    await waitFor(() => {
      expect(api.getInventory).toHaveBeenLastCalledWith(
        expect.objectContaining({ search: "Insulin" })
      );
    });
  });
});
