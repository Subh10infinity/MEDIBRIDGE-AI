from datetime import date, timedelta
import json
import math
from pathlib import Path
import random
from typing import Dict, List

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.models.domain import (
    BatchStatus,
    ConsumptionRecord,
    Facility,
    FacilityMedicinePolicy,
    InventoryBatch,
    Medicine,
    PurchaseOrder,
    PurchaseOrderStatus,
    Supplier,
    User,
    UserRole,
)

FACILITY_DEFINITIONS = [
    ("FAC-01", "Metro General Tertiary Hospital", "Tertiary Hospital", "12 MG Road", "Bengaluru", 12.9716, 77.5946, "Dr. Kavita Rao", "+91-80-22110001", "kavita.rao@medibridge.sim", True),
    ("FAC-02", "Northview District Hospital", "District Hospital", "48 Bellary Highway", "Yelahanka", 13.1007, 77.5963, "Dr. Rajesh Menon", "+91-80-22110002", "rajesh.menon@medibridge.sim", True),
    ("FAC-03", "Eastside Community Health Center", "Community Clinic", "88 Whitefield Main", "Whitefield", 12.9698, 77.7500, "Dr. Priya Nair", "+91-80-22110003", "priya.nair@medibridge.sim", True),
    ("FAC-04", "Southridge Primary Care Clinic", "Primary Health Center", "19 Bannerghatta Rd", "Jayanagar", 12.9250, 77.5938, "Dr. Arvind Kulkarni", "+91-80-22110004", "arvind.k@medibridge.sim", False),
    ("FAC-05", "Westgate Medical Center", "District Hospital", "72 Tumkur Road", "Rajajinagar", 12.9982, 77.5530, "Dr. Sneha Joshi", "+91-80-22110005", "sneha.j@medibridge.sim", True),
    ("FAC-06", "Kolar Rural Referral Hospital", "District Hospital", "5 NH-75 Bypass", "Kolar", 13.1367, 78.1292, "Dr. Suresh Babu", "+91-81-52220006", "suresh.b@medibridge.sim", True),
    ("FAC-07", "Tumkur Maternal & Child Clinic", "Primary Health Center", "14 BH Road", "Tumkur", 13.3379, 77.1173, "Dr. Ananya Sharma", "+91-81-62220007", "ananya.s@medibridge.sim", True),
    ("FAC-08", "Ramanagara Sub-District Clinic", "Community Clinic", "31 Mysore Highway", "Ramanagara", 12.7150, 77.2812, "Dr. Kiran Gowda", "+91-80-27270008", "kiran.g@medibridge.sim", False),
    ("FAC-09", "Hosur Industrial Trauma Hospital", "District Hospital", "104 Sipcot Phase II", "Hosur", 12.7409, 77.8253, "Dr. Deepa Krishnan", "+91-43-44220009", "deepa.k@medibridge.sim", True),
    ("FAC-10", "Chikkaballapur Primary Health Unit", "Primary Health Center", "9 Nandi Cross", "Chikkaballapur", 13.4355, 77.7315, "Dr. Mahesh Hegde", "+91-81-56220010", "mahesh.h@medibridge.sim", False),
    ("FAC-11", "Mandya Regional Medical Hub", "Tertiary Hospital", "60 Sugar Town Ave", "Mandya", 12.5218, 76.8951, "Dr. Lakshmi Devi", "+91-82-32220011", "lakshmi.d@medibridge.sim", True),
    ("FAC-12", "Devanahalli Airport Emergency Clinic", "Community Clinic", "3 Terminal Blvd", "Devanahalli", 13.2468, 77.7131, "Dr. Farhan Ahmed", "+91-80-27680012", "farhan.a@medibridge.sim", True),
]

MEDICINE_DEFINITIONS = [
    ("MED-001", "Amoxicillin", "Amoxicillin", "250 mg", "Capsule", "capsule", "Antibiotic", "Room Temperature", 3.5, True),
    ("MED-002", "Amoxicillin", "Amoxicillin", "500 mg", "Capsule", "capsule", "Antibiotic", "Room Temperature", 5.2, True),
    ("MED-003", "Paracetamol", "Acetaminophen", "500 mg", "Tablet", "tablet", "Analgesic", "Room Temperature", 1.2, True),
    ("MED-004", "Paracetamol", "Acetaminophen", "120 mg/5mL", "Syrup", "bottle", "Analgesic", "Room Temperature", 28.0, True),
    ("MED-005", "Metformin", "Metformin HCl", "500 mg", "Tablet", "tablet", "Antidiabetic", "Room Temperature", 2.4, True),
    ("MED-006", "Metformin", "Metformin HCl", "850 mg", "Tablet", "tablet", "Antidiabetic", "Room Temperature", 3.6, True),
    ("MED-007", "Insulin Glargine", "Insulin Glargine", "100 IU/mL", "Injection Pen", "pen", "Antidiabetic", "Refrigerated 2-8C", 320.0, True),
    ("MED-008", "Insulin Regular", "Human Insulin", "40 IU/mL", "Vial", "vial", "Antidiabetic", "Refrigerated 2-8C", 145.0, True),
    ("MED-009", "Azithromycin", "Azithromycin", "500 mg", "Tablet", "tablet", "Antibiotic", "Room Temperature", 14.0, True),
    ("MED-010", "Ceftriaxone", "Ceftriaxone Sodium", "1 g", "IV Vial", "vial", "Antibiotic", "Controlled Dry", 48.0, True),
    ("MED-011", "Amlodipine", "Amlodipine Besylate", "5 mg", "Tablet", "tablet", "Cardiovascular", "Room Temperature", 2.8, True),
    ("MED-012", "Atorvastatin", "Atorvastatin Calcium", "20 mg", "Tablet", "tablet", "Cardiovascular", "Room Temperature", 6.5, True),
    ("MED-013", "Losartan", "Losartan Potassium", "50 mg", "Tablet", "tablet", "Cardiovascular", "Room Temperature", 4.1, True),
    ("MED-014", "Salbutamol", "Albuterol Sulfate", "100 mcg/dose", "Inhaler", "inhaler", "Respiratory", "Room Temperature", 110.0, True),
    ("MED-015", "Budesonide", "Budesonide", "200 mcg", "Inhaler", "inhaler", "Respiratory", "Room Temperature", 185.0, False),
    ("MED-016", "Epinephrine", "Epinephrine", "1 mg/mL", "Ampoule", "ampoule", "Emergency", "Controlled Dry", 42.0, True),
    ("MED-017", "Oxytocin", "Oxytocin", "10 IU/mL", "Ampoule", "ampoule", "Maternal Care", "Refrigerated 2-8C", 24.0, True),
    ("MED-018", "Oral Rehydration Salts", "ORS WHO Formula", "20.5 g", "Sachet", "sachet", "Gastrointestinal", "Room Temperature", 4.0, True),
    ("MED-019", "Omeprazole", "Omeprazole", "20 mg", "Capsule", "capsule", "Gastrointestinal", "Room Temperature", 3.1, False),
    ("MED-020", "Ciprofloxacin", "Ciprofloxacin", "500 mg", "Tablet", "tablet", "Antibiotic", "Room Temperature", 6.2, True),
    ("MED-021", "Heparin Sodium", "Heparin", "5000 IU/mL", "Vial", "vial", "Anticoagulant", "Refrigerated 2-8C", 95.0, True),
    ("MED-022", "Dexamethasone", "Dexamethasone", "4 mg/mL", "Injection", "vial", "Corticosteroid", "Room Temperature", 18.0, True),
    ("MED-023", "Furosemide", "Furosemide", "40 mg", "Tablet", "tablet", "Diuretic", "Room Temperature", 2.0, True),
    ("MED-024", "Ondansetron", "Ondansetron", "4 mg", "Tablet", "tablet", "Antiemetic", "Room Temperature", 5.5, False),
]

SUPPLIER_DEFINITIONS = [
    ("BioCore Pharma Distributors", "orders@biocore-sim.local", 5, 0.97),
    ("MedLine ColdChain Logistics", "coldchain@medline-sim.local", 7, 0.94),
    ("Apex Essential Generics", "supply@apexgen-sim.local", 9, 0.91),
    ("Vanguard Critical Supply", "dispatch@vanguard-sim.local", 4, 0.96),
]


def seed_database(db: Session, force: bool = False) -> Dict[str, int]:
    """
    Seed the database deterministically with 12 facilities, 24 medicines,
    multiple batches per pair, 100 days of historical consumption, suppliers,
    policies, pending POs, and role-based demo users.
    """
    settings = get_settings()
    rng = random.Random(settings.SIMULATION_SEED)
    today = date.today()

    existing_users = db.scalar(select(func.count(User.id))) or 0
    existing_facilities = db.scalar(select(func.count(Facility.id))) or 0
    if existing_users > 0 and existing_facilities > 0 and not force:
        return {"seeded": 0}

    # 1. Facilities
    facilities: List[Facility] = []
    for code, name, ftype, addr, city, lat, lon, cname, cphone, cemail, cold in FACILITY_DEFINITIONS:
        fac = Facility(
            code=code,
            name=name,
            facility_type=ftype,
            address=addr,
            city=city,
            latitude=lat,
            longitude=lon,
            contact_name=cname,
            contact_phone=cphone,
            contact_email=cemail,
            cold_chain_capable=cold,
            is_simulation_entity=False,
        )
        db.add(fac)
        facilities.append(fac)
    db.flush()

    # 2. Demo Users (passwords hashed with Argon2id)
    demo_users = [
        ("admin", "admin@medibridge.ai", "Dr. Elena Vance (Network Admin)", "Admin@MediBridge2026", UserRole.ADMIN.value, None),
        ("manager1", "manager1@medibridge.ai", "Dr. Kavita Rao (Facility Manager)", "Manager@MediBridge2026", UserRole.FACILITY_MANAGER.value, facilities[0].id),
        ("manager2", "manager2@medibridge.ai", "Dr. Priya Nair (Facility Manager)", "Manager@MediBridge2026", UserRole.FACILITY_MANAGER.value, facilities[2].id),
        ("pharmacist1", "pharmacist1@medibridge.ai", "Arjun Das (Lead Pharmacist)", "Pharma@MediBridge2026", UserRole.PHARMACIST.value, facilities[1].id),
    ]
    for uname, email, full_name, pwd, role, fac_id in demo_users:
        if not db.scalar(select(User).where(User.username == uname)):
            db.add(
                User(
                    username=uname,
                    email=email,
                    full_name=full_name,
                    hashed_password=hash_password(pwd),
                    role=role,
                    facility_id=fac_id,
                    is_active=True,
                )
            )

    # 3. Suppliers & Medicines
    suppliers: List[Supplier] = []
    for s_name, s_email, lead, rel in SUPPLIER_DEFINITIONS:
        sup = Supplier(
            name=s_name,
            contact_email=s_email,
            default_lead_time_days=lead,
            reliability_score=rel,
        )
        db.add(sup)
        suppliers.append(sup)

    medicines: List[Medicine] = []
    for sku, name, gen, strength, form, uom, cat, storage, cost, critical in MEDICINE_DEFINITIONS:
        med = Medicine(
            sku=sku,
            name=name,
            generic_name=gen,
            strength=strength,
            dosage_form=form,
            unit_of_measurement=uom,
            category=cat,
            storage_requirement=storage,
            unit_cost=cost,
            is_critical_essential=critical,
        )
        db.add(med)
        medicines.append(med)
    db.flush()

    # 4. Tracked facility-medicine pairs, batches, policies, and 100 days of consumption
    batch_rows: List[InventoryBatch] = []
    consumption_rows: List[ConsumptionRecord] = []
    policy_rows: List[FacilityMedicinePolicy] = []

    history_days = 100
    pair_count = 0

    for fi, fac in enumerate(facilities):
        for mi, med in enumerate(medicines):
            # Skip refrigerated meds in non-cold-chain facilities
            if "refrigerated" in med.storage_requirement.lower() and not fac.cold_chain_capable:
                continue

            # Assign ~10-12 medicines per facility (plus core antibiotics/analgesics everywhere)
            if mi > 7 and (fi + mi) % 2 != 0:
                continue

            pair_count += 1
            supplier = suppliers[(fi + mi) % len(suppliers)]
            lead_time = supplier.default_lead_time_days + ((fi + mi) % 3)

            # Base daily demand depends on facility tier and medicine category
            tier_mult = 2.4 if fac.facility_type == "Tertiary Hospital" else 1.5 if fac.facility_type == "District Hospital" else 0.9
            base_daily = max(1.5, round((2.0 + (mi % 5) * 1.1) * tier_mult, 1))

            # Assign demand pattern: stable, increasing, decreasing, or seasonal
            pattern = (fi + mi) % 4  # 0=stable, 1=increasing, 2=decreasing, 3=seasonal
            safety_stock = max(8, int(round(base_daily * 4.5)))
            moq = max(15, int(round(base_daily * 7)))

            policy_rows.append(
                FacilityMedicinePolicy(
                    facility_id=fac.id,
                    medicine_id=med.id,
                    supplier_id=supplier.id,
                    safety_stock=safety_stock,
                    lead_time_days=lead_time,
                    min_order_quantity=moq,
                    target_coverage_days=21,
                )
            )

            # Generate 100 days of historical consumption
            for d_idx in range(history_days, 0, -1):
                c_date = today - timedelta(days=d_idx)
                progress = (history_days - d_idx) / history_days
                weekday_factor = 0.82 if c_date.weekday() >= 5 else 1.07

                if pattern == 1:
                    trend_factor = 0.75 + 0.55 * progress
                elif pattern == 2:
                    trend_factor = 1.25 - 0.45 * progress
                elif pattern == 3:
                    trend_factor = 1.0 + 0.30 * math.sin(2.0 * math.pi * c_date.timetuple().tm_yday / 365.25)
                else:
                    trend_factor = 1.0

                noise = rng.uniform(0.75, 1.25)
                qty = max(1, int(round(base_daily * trend_factor * weekday_factor * noise)))
                consumption_rows.append(
                    ConsumptionRecord(
                        facility_id=fac.id,
                        medicine_id=med.id,
                        quantity_consumed=qty,
                        consumption_date=c_date,
                        notes="Simulated historical consumption",
                    )
                )

            # Create internally consistent current stock profiles:
            # Some facilities face imminent shortages (so redistribution & procurement trigger!),
            # some hubs hold healthy surpluses, and some hold near-expiry batches!
            profile = (fi * 3 + mi) % 7
            if profile == 0:
                # Critical shortage (1.5 - 2.5 days stock)
                total_stock = max(2, int(round(base_daily * rng.uniform(1.4, 2.6))))
                exp_days_1 = rng.randint(45, 120)
                exp_days_2 = None
            elif profile == 1:
                # High risk (4 - 6 days stock)
                total_stock = max(4, int(round(base_daily * rng.uniform(3.8, 5.8))))
                exp_days_1 = rng.randint(60, 180)
                exp_days_2 = None
            elif profile in (2, 3):
                # Generous donor surplus (25 - 45 days stock, multi-batch)
                total_stock = int(round(base_daily * rng.uniform(26, 44)))
                exp_days_1 = rng.randint(25, 55) if profile == 2 else rng.randint(90, 180)
                exp_days_2 = rng.randint(200, 360)
            elif profile == 4:
                # Expiry-risk overstock (batch expiring soon before normal consumption)
                total_stock = int(round(base_daily * 38))
                exp_days_1 = rng.randint(14, 26)
                exp_days_2 = rng.randint(160, 260)
            else:
                # Healthy balanced stock (14 - 22 days)
                total_stock = int(round(base_daily * rng.uniform(14, 22)))
                exp_days_1 = rng.randint(75, 140)
                exp_days_2 = rng.randint(180, 300)

            if exp_days_2 is None:
                batch_rows.append(
                    InventoryBatch(
                        facility_id=fac.id,
                        medicine_id=med.id,
                        batch_number=f"B{fac.id:02d}{med.id:02d}-01",
                        available_quantity=total_stock,
                        initial_quantity=total_stock + int(base_daily * 20),
                        manufacturing_date=today - timedelta(days=120),
                        expiry_date=today + timedelta(days=exp_days_1),
                        storage_requirement=med.storage_requirement,
                        status=BatchStatus.ACTIVE.value,
                    )
                )
            else:
                b1_qty = int(round(total_stock * 0.55))
                b2_qty = max(1, total_stock - b1_qty)
                batch_rows.append(
                    InventoryBatch(
                        facility_id=fac.id,
                        medicine_id=med.id,
                        batch_number=f"B{fac.id:02d}{med.id:02d}-01",
                        available_quantity=b1_qty,
                        initial_quantity=b1_qty + int(base_daily * 15),
                        manufacturing_date=today - timedelta(days=180),
                        expiry_date=today + timedelta(days=exp_days_1),
                        storage_requirement=med.storage_requirement,
                        status=BatchStatus.ACTIVE.value,
                    )
                )
                batch_rows.append(
                    InventoryBatch(
                        facility_id=fac.id,
                        medicine_id=med.id,
                        batch_number=f"B{fac.id:02d}{med.id:02d}-02",
                        available_quantity=b2_qty,
                        initial_quantity=b2_qty + int(base_daily * 10),
                        manufacturing_date=today - timedelta(days=60),
                        expiry_date=today + timedelta(days=exp_days_2),
                        storage_requirement=med.storage_requirement,
                        status=BatchStatus.ACTIVE.value,
                    )
                )

    db.add_all(policy_rows)
    db.add_all(batch_rows)
    db.add_all(consumption_rows)
    db.flush()

    # 5. Seed a few pending purchase orders for realism
    po_samples = [
        (facilities[3].id, medicines[2].id, suppliers[0].id, 60, 3),
        (facilities[7].id, medicines[4].id, suppliers[2].id, 80, 5),
        (facilities[9].id, medicines[0].id, suppliers[1].id, 45, 4),
    ]
    for idx, (fid, mid, sid, qty, eta_days) in enumerate(po_samples, start=1):
        db.add(
            PurchaseOrder(
                po_number=f"PO-{today.strftime('%Y%m')}-{idx:04d}",
                facility_id=fid,
                medicine_id=mid,
                supplier_id=sid,
                quantity_ordered=qty,
                order_date=today - timedelta(days=2),
                expected_delivery_date=today + timedelta(days=eta_days),
                status=PurchaseOrderStatus.PENDING.value,
            )
        )

    db.commit()

    summary = {
        "seeded": 1,
        "seed": settings.SIMULATION_SEED,
        "facilities": len(facilities),
        "medicines": len(medicines),
        "tracked_pairs": pair_count,
        "batches": len(batch_rows),
        "consumption_records": len(consumption_rows),
        "history_days": history_days,
        "is_simulated_data": True,
    }
    try:
        data_dir = Path(__file__).resolve().parents[3] / "data"
        data_dir.mkdir(parents=True, exist_ok=True)
        (data_dir / "simulated_seed_summary.json").write_text(
            json.dumps(summary, indent=2), encoding="utf-8"
        )
    except Exception:
        pass

    return summary
