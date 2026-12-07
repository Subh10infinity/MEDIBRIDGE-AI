from datetime import timedelta


def test_login_and_invalid_credentials(client, sample_world):
    # Valid login
    resp = client.post(
        "/api/auth/login",
        json={"username": "admin_test", "password": "Secret123!"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert "access_token" in body
    assert body["user"]["role"] == "ADMIN"

    # Invalid password
    bad = client.post(
        "/api/auth/login",
        json={"username": "admin_test", "password": "WrongPassword"},
    )
    assert bad.status_code == 401


def test_register_role_escalation_blocked_for_non_admin(client, sample_world):
    resp = client.post(
        "/api/auth/register",
        json={
            "username": "rogue_admin",
            "email": "rogue@medibridge.org",
            "full_name": "Rogue",
            "password": "Password123!",
            "role": "ADMIN",
        },
    )
    assert resp.status_code == 403

    # Standard PHARMACIST registration succeeds
    ok = client.post(
        "/api/auth/register",
        json={
            "username": "new_pharma",
            "email": "newp@medibridge.org",
            "full_name": "New Pharmacist",
            "password": "Password123!",
            "role": "PHARMACIST",
            "facility_id": sample_world["fac_a"].id,
        },
    )
    assert ok.status_code == 201
    assert ok.json()["role"] == "PHARMACIST"


def test_rbac_facility_scoping_and_transfer_approval_enforcement(client, sample_world):
    today = sample_world["today"]

    # Unauthenticated request rejected
    unauth = client.get("/api/inventory")
    assert unauth.status_code == 401

    # Facility manager C cannot create inventory for Facility A
    forbidden_inv = client.post(
        "/api/inventory",
        headers=sample_world["mgr_c_headers"],
        json={
            "facility_id": sample_world["fac_a"].id,
            "medicine_id": sample_world["med"].id,
            "batch_number": "UNAUTH-01",
            "quantity": 10,
            "manufacturing_date": (today - timedelta(days=5)).isoformat(),
            "expiry_date": (today + timedelta(days=90)).isoformat(),
        },
    )
    assert forbidden_inv.status_code == 403

    # Pharmacist cannot generate or approve redistribution proposals
    forbidden_gen = client.post(
        "/api/redistribution/generate",
        headers=sample_world["pharma_a_headers"],
    )
    assert forbidden_gen.status_code == 403
