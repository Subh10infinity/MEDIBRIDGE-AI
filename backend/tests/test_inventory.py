from datetime import timedelta


def test_valid_inventory_creation_and_listing(client, sample_world):
    today = sample_world["today"]
    resp = client.post(
        "/api/inventory",
        headers=sample_world["admin_headers"],
        json={
            "facility_id": sample_world["fac_a"].id,
            "medicine_id": sample_world["med"].id,
            "batch_number": "BATCH-VALID-01",
            "quantity": 120,
            "manufacturing_date": (today - timedelta(days=30)).isoformat(),
            "expiry_date": (today + timedelta(days=180)).isoformat(),
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["batch_number"] == "BATCH-VALID-01"
    assert data["available_quantity"] == 120
    assert data["status"] == "ACTIVE"

    list_resp = client.get("/api/inventory", headers=sample_world["admin_headers"])
    assert list_resp.status_code == 200
    items = list_resp.json()["items"]
    assert len(items) == 1
    assert items[0]["usable_quantity"] == 120


def test_invalid_inventory_quantity_and_expiry_rejected(client, sample_world):
    today = sample_world["today"]
    # Zero / negative quantity rejected by Pydantic
    resp_qty = client.post(
        "/api/inventory",
        headers=sample_world["admin_headers"],
        json={
            "facility_id": sample_world["fac_a"].id,
            "medicine_id": sample_world["med"].id,
            "batch_number": "BATCH-BAD-QTY",
            "quantity": -5,
            "manufacturing_date": (today - timedelta(days=30)).isoformat(),
            "expiry_date": (today + timedelta(days=90)).isoformat(),
        },
    )
    assert resp_qty.status_code == 422

    # Expiry <= manufacturing rejected
    resp_exp = client.post(
        "/api/inventory",
        headers=sample_world["admin_headers"],
        json={
            "facility_id": sample_world["fac_a"].id,
            "medicine_id": sample_world["med"].id,
            "batch_number": "BATCH-BAD-EXP",
            "quantity": 25,
            "manufacturing_date": today.isoformat(),
            "expiry_date": (today - timedelta(days=5)).isoformat(),
        },
    )
    assert resp_exp.status_code == 422


def test_cold_chain_constraint_on_inventory_creation(client, sample_world):
    today = sample_world["today"]
    # fac_c has cold_chain_capable=False
    resp = client.post(
        "/api/inventory",
        headers=sample_world["admin_headers"],
        json={
            "facility_id": sample_world["fac_c"].id,
            "medicine_id": sample_world["med_cold"].id,
            "batch_number": "COLD-01",
            "quantity": 10,
            "manufacturing_date": (today - timedelta(days=10)).isoformat(),
            "expiry_date": (today + timedelta(days=120)).isoformat(),
        },
    )
    assert resp.status_code == 400
    assert "cold-chain" in resp.json()["detail"].lower()


def test_fefo_batch_selection_consumption(client, db_session, sample_world):
    today = sample_world["today"]
    fac_a = sample_world["fac_a"]
    med = sample_world["med"]

    # Create later-expiring batch first, then earlier-expiring batch
    for bno, qty, exp_days in [("B-LATE", 50, 120), ("B-EARLY", 30, 20)]:
        r = client.post(
            "/api/inventory",
            headers=sample_world["admin_headers"],
            json={
                "facility_id": fac_a.id,
                "medicine_id": med.id,
                "batch_number": bno,
                "quantity": qty,
                "manufacturing_date": (today - timedelta(days=40)).isoformat(),
                "expiry_date": (today + timedelta(days=exp_days)).isoformat(),
            },
        )
        assert r.status_code == 201

    # Consume 40 units -> must drain B-EARLY (30) first, then 10 from B-LATE
    consume_resp = client.post(
        "/api/inventory/consume",
        headers=sample_world["pharma_a_headers"],
        json={
            "facility_id": fac_a.id,
            "medicine_id": med.id,
            "quantity": 40,
            "notes": "Ward dispensing",
        },
    )
    assert consume_resp.status_code == 200, consume_resp.text
    allocs = consume_resp.json()["fefo_allocations"]
    assert len(allocs) == 2
    assert allocs[0]["batch_number"] == "B-EARLY"
    assert allocs[0]["quantity_consumed"] == 30
    assert allocs[0]["remaining_in_batch"] == 0
    assert allocs[1]["batch_number"] == "B-LATE"
    assert allocs[1]["quantity_consumed"] == 10
    assert allocs[1]["remaining_in_batch"] == 40
