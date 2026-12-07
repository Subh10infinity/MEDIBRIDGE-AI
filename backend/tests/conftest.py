from datetime import date, timedelta
import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.cache import intelligence_cache
from app.core.security import create_access_token, hash_password
from app.database.session import Base, get_db
from app.main import create_app
from app.models.domain import (
    BatchStatus,
    ConsumptionRecord,
    Facility,
    FacilityMedicinePolicy,
    InventoryBatch,
    Medicine,
    Supplier,
    User,
    UserRole,
)


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
    db = TestingSession()
    intelligence_cache.clear()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        intelligence_cache.clear()


@pytest.fixture()
def client(db_session):
    app = create_app(seed_on_startup=False)

    def _override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture()
def sample_world(db_session):
    """Create deterministic fixtures for testing facilities, medicines, users, and policies."""
    today = date.today()
    fac_a = Facility(
        code="T-FAC-A",
        name="Alpha Clinic",
        facility_type="Community Clinic",
        address="1 Alpha Way",
        city="North",
        latitude=12.97,
        longitude=77.59,
        contact_name="Dr. A",
        contact_phone="111",
        contact_email="a@test.local",
        cold_chain_capable=True,
    )
    fac_b = Facility(
        code="T-FAC-B",
        name="Beta Hub",
        facility_type="Tertiary Hospital",
        address="2 Beta Way",
        city="Center",
        latitude=13.05,
        longitude=77.62,
        contact_name="Dr. B",
        contact_phone="222",
        contact_email="b@test.local",
        cold_chain_capable=True,
    )
    fac_c = Facility(
        code="T-FAC-C",
        name="Gamma Remote",
        facility_type="Primary Health Center",
        address="3 Gamma Rd",
        city="Far",
        latitude=28.61,
        longitude=77.20,
        contact_name="Dr. C",
        contact_phone="333",
        contact_email="c@test.local",
        cold_chain_capable=False,
    )
    db_session.add_all([fac_a, fac_b, fac_c])
    db_session.flush()

    med = Medicine(
        sku="T-MED-1",
        name="Amoxicillin",
        generic_name="Amoxicillin",
        strength="500 mg",
        dosage_form="Capsule",
        unit_of_measurement="capsule",
        category="Antibiotic",
        storage_requirement="Room Temperature",
        unit_cost=5.0,
        is_critical_essential=True,
    )
    med_cold = Medicine(
        sku="T-MED-COLD",
        name="Insulin Glargine",
        generic_name="Insulin Glargine",
        strength="100 IU/mL",
        dosage_form="Injection Pen",
        unit_of_measurement="pen",
        category="Antidiabetic",
        storage_requirement="Refrigerated 2-8C",
        unit_cost=300.0,
        is_critical_essential=True,
    )
    supplier = Supplier(
        name="Test Supplier",
        contact_email="sup@test.local",
        default_lead_time_days=6,
        reliability_score=0.95,
    )
    db_session.add_all([med, med_cold, supplier])
    db_session.flush()

    admin = User(
        username="admin_test",
        email="admin@test.local",
        full_name="Admin User",
        hashed_password=hash_password("Secret123!"),
        role=UserRole.ADMIN.value,
        facility_id=None,
    )
    mgr_a = User(
        username="mgr_a",
        email="mgra@test.local",
        full_name="Manager A",
        hashed_password=hash_password("Secret123!"),
        role=UserRole.FACILITY_MANAGER.value,
        facility_id=fac_a.id,
    )
    mgr_c = User(
        username="mgr_c",
        email="mgrc@test.local",
        full_name="Manager C",
        hashed_password=hash_password("Secret123!"),
        role=UserRole.FACILITY_MANAGER.value,
        facility_id=fac_c.id,
    )
    pharma_a = User(
        username="pharma_a",
        email="pharmaa@test.local",
        full_name="Pharmacist A",
        hashed_password=hash_password("Secret123!"),
        role=UserRole.PHARMACIST.value,
        facility_id=fac_a.id,
    )
    db_session.add_all([admin, mgr_a, mgr_c, pharma_a])
    db_session.flush()

    return {
        "today": today,
        "fac_a": fac_a,
        "fac_b": fac_b,
        "fac_c": fac_c,
        "med": med,
        "med_cold": med_cold,
        "supplier": supplier,
        "admin": admin,
        "mgr_a": mgr_a,
        "mgr_c": mgr_c,
        "pharma_a": pharma_a,
        "admin_headers": {"Authorization": f"Bearer {create_access_token(admin.username, admin.role, None)}"},
        "mgr_a_headers": {"Authorization": f"Bearer {create_access_token(mgr_a.username, mgr_a.role, fac_a.id)}"},
        "mgr_c_headers": {"Authorization": f"Bearer {create_access_token(mgr_c.username, mgr_c.role, fac_c.id)}"},
        "pharma_a_headers": {"Authorization": f"Bearer {create_access_token(pharma_a.username, pharma_a.role, fac_a.id)}"},
    }
