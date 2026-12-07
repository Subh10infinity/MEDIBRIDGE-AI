def test_medicine_x_end_to_end_simulation(client, sample_world):
    resp = client.post(
        "/api/simulation/medicine-shortage",
        headers=sample_world["admin_headers"],
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()

    assert data["supplier_lead_time_days"] == 6
    assert len(data["before_state"]) == 3

    before_by_name = {row["facility_name"]: row for row in data["before_state"]}
    fac_a_before = next(v for k, v in before_by_name.items() if "Facility A" in k)
    fac_b_before = next(v for k, v in before_by_name.items() if "Facility B" in k)
    fac_c_before = next(v for k, v in before_by_name.items() if "Facility C" in k)

    assert fac_a_before["available_stock"] == 5
    assert fac_a_before["days_of_stock"] == 1.67
    assert fac_a_before["risk_level"] == "Critical"
    assert fac_a_before["can_procurement_arrive_in_time"] is False
    assert fac_b_before["available_stock"] == 100
    assert fac_c_before["available_stock"] == 20

    # Verify exact 13-unit recommendation from Facility B to Facility A
    proposal = data["proposed_transfer"]
    assert proposal is not None
    assert proposal["recommended_quantity"] == 13
    assert "Facility B" in proposal["source_facility_name"]
    assert "Facility A" in proposal["destination_facility_name"]

    after_by_name = {row["facility_name"]: row for row in data["after_transfer_state"]}
    fac_a_after = next(v for k, v in after_by_name.items() if "Facility A" in k)
    fac_b_after = next(v for k, v in after_by_name.items() if "Facility B" in k)
    fac_c_after = next(v for k, v in after_by_name.items() if "Facility C" in k)

    assert fac_a_after["projected_stock"] == 18
    assert fac_a_after["projected_days_of_stock"] == 6.0
    assert fac_b_after["projected_stock"] == 87
    assert fac_c_after["projected_stock"] == 20

    # Verify procurement after transfer still recommends replenishing beyond lead-time horizon
    assert data["procurement_after_transfer"] is not None
    assert data["procurement_after_transfer"]["recommended_quantity"] > 0

    # Verify executive dashboard reflects real data
    dash = client.get("/api/insights/dashboard", headers=sample_world["admin_headers"])
    assert dash.status_code == 200
    assert dash.json()["total_facilities"] >= 6

    # Verify simulation reset works cleanly
    reset_resp = client.post("/api/simulation/reset", headers=sample_world["admin_headers"])
    assert reset_resp.status_code == 200
    assert reset_resp.json()["status"] == "reset"
