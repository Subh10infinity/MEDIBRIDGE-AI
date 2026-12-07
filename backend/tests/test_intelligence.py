from datetime import timedelta

from app.models.domain import (
    BatchStatus,
    ConsumptionRecord,
    FacilityMedicinePolicy,
    InventoryBatch,
    PurchaseOrder,
    PurchaseOrderStatus,
)
from app.services.expiry import get_expiry_risks
from app.services.forecasting import compute_forecast
from app.services.procurement import get_procurement_recommendations
from app.services.stockout import evaluate_stockout_for_pair


def test_stockout_and_reorder_point_calculation(db_session, sample_world):
    today = sample_world["today"]
    fac_a = sample_world["fac_a"]
    med = sample_world["med"]

    db_session.add(
        FacilityMedicinePolicy(
            facility_id=fac_a.id,
            medicine_id=med.id,
            supplier_id=sample_world["supplier"].id,
            safety_stock=10,
            lead_time_days=5,
            min_order_quantity=20,
            target_coverage_days=14,
        )
    )
    db_session.add(
        InventoryBatch(
            facility_id=fac_a.id,
            medicine_id=med.id,
            batch_number="STK-01",
            available_quantity=12,
            initial_quantity=50,
            manufacturing_date=today - timedelta(days=60),
            expiry_date=today + timedelta(days=120),
            status=BatchStatus.ACTIVE.value,
        )
    )
    # 10 days of 4 units/day -> ADC = 4.0, DOS = 12 / 4 = 3.0, ROP = 4 * 5 + 10 = 30
    for d in range(10, 0, -1):
        db_session.add(
            ConsumptionRecord(
                facility_id=fac_a.id,
                medicine_id=med.id,
                quantity_consumed=4,
                consumption_date=today - timedelta(days=d),
            )
        )
    db_session.commit()

    alert = evaluate_stockout_for_pair(db_session, fac_a.id, med.id, ref_date=today)
    assert alert is not None
    assert alert.average_daily_consumption == 4.0
    assert alert.forecast_daily_consumption == 4.0
    assert alert.days_of_stock == 3.0
    assert alert.reorder_point == 30.0
    assert alert.risk_level == "Critical"
    assert alert.can_procurement_arrive_in_time is False
    assert alert.reorder_required is True


def test_zero_consumption_and_zero_stock_and_missing_history_edge_cases(db_session, sample_world):
    today = sample_world["today"]
    fac_a = sample_world["fac_a"]
    fac_b = sample_world["fac_b"]
    med = sample_world["med"]

    # Case 1: Missing historical consumption, positive stock
    db_session.add(
        FacilityMedicinePolicy(
            facility_id=fac_a.id,
            medicine_id=med.id,
            safety_stock=10,
            lead_time_days=5,
            min_order_quantity=15,
            target_coverage_days=14,
        )
    )
    db_session.add(
        InventoryBatch(
            facility_id=fac_a.id,
            medicine_id=med.id,
            batch_number="ZERO-CONS-01",
            available_quantity=25,
            initial_quantity=25,
            manufacturing_date=today - timedelta(days=10),
            expiry_date=today + timedelta(days=100),
            status=BatchStatus.ACTIVE.value,
        )
    )

    # Case 2: Zero usable stock with active history
    db_session.add(
        FacilityMedicinePolicy(
            facility_id=fac_b.id,
            medicine_id=med.id,
            safety_stock=10,
            lead_time_days=5,
            min_order_quantity=15,
            target_coverage_days=14,
        )
    )
    db_session.add(
        InventoryBatch(
            facility_id=fac_b.id,
            medicine_id=med.id,
            batch_number="ZERO-STK-01",
            available_quantity=0,
            initial_quantity=20,
            manufacturing_date=today - timedelta(days=30),
            expiry_date=today + timedelta(days=100),
            status=BatchStatus.DEPLETED.value,
        )
    )
    for d in range(7, 0, -1):
        db_session.add(
            ConsumptionRecord(
                facility_id=fac_b.id,
                medicine_id=med.id,
                quantity_consumed=3,
                consumption_date=today - timedelta(days=d),
            )
        )
    db_session.commit()

    fc_missing = compute_forecast(db_session, fac_a.id, med.id, horizon_days=7, ref_date=today)
    assert fc_missing.is_baseline_estimate is True
    assert fc_missing.data_points_count == 0
    assert fc_missing.average_daily_forecast == 0.0

    alert_zero_cons = evaluate_stockout_for_pair(db_session, fac_a.id, med.id, ref_date=today)
    assert alert_zero_cons.days_of_stock is None
    assert alert_zero_cons.risk_level == "Low"

    alert_zero_stock = evaluate_stockout_for_pair(db_session, fac_b.id, med.id, ref_date=today)
    assert alert_zero_stock.usable_stock == 0
    assert alert_zero_stock.days_of_stock == 0.0
    assert alert_zero_stock.risk_level == "Critical"


def test_expiry_risk_calculation_fefo_multi_batch(db_session, sample_world):
    today = sample_world["today"]
    fac_a = sample_world["fac_a"]
    med = sample_world["med"]

    # Demand = 2 units/day
    for d in range(10, 0, -1):
        db_session.add(
            ConsumptionRecord(
                facility_id=fac_a.id,
                medicine_id=med.id,
                quantity_consumed=2,
                consumption_date=today - timedelta(days=d),
            )
        )
    # Batch 1: 40 units expiring in 10 days -> only 20 units consumable -> 20 at risk
    # Batch 2: 50 units expiring in 25 days -> remaining window 15 days * 2 = 30 consumable -> 20 at risk
    db_session.add_all([
        InventoryBatch(
            facility_id=fac_a.id,
            medicine_id=med.id,
            batch_number="EXP-B1",
            available_quantity=40,
            initial_quantity=40,
            manufacturing_date=today - timedelta(days=100),
            expiry_date=today + timedelta(days=10),
            status=BatchStatus.ACTIVE.value,
        ),
        InventoryBatch(
            facility_id=fac_a.id,
            medicine_id=med.id,
            batch_number="EXP-B2",
            available_quantity=50,
            initial_quantity=50,
            manufacturing_date=today - timedelta(days=80),
            expiry_date=today + timedelta(days=25),
            status=BatchStatus.ACTIVE.value,
        ),
    ])
    db_session.commit()

    risks = get_expiry_risks(db_session, facility_id=fac_a.id, medicine_id=med.id, ref_date=today)
    by_batch = {r.batch_number: r for r in risks}
    assert by_batch["EXP-B1"].expected_consumption_before_expiry == 20.0
    assert by_batch["EXP-B1"].estimated_units_at_risk == 20
    assert by_batch["EXP-B1"].potential_wastage_value == 100.0
    assert by_batch["EXP-B2"].expected_consumption_before_expiry == 30.0
    assert by_batch["EXP-B2"].estimated_units_at_risk == 20


def test_procurement_accounts_for_pending_po_and_excludes_expired(db_session, sample_world):
    today = sample_world["today"]
    fac_a = sample_world["fac_a"]
    med = sample_world["med"]

    db_session.add(
        FacilityMedicinePolicy(
            facility_id=fac_a.id,
            medicine_id=med.id,
            supplier_id=sample_world["supplier"].id,
            safety_stock=10,
            lead_time_days=5,
            min_order_quantity=10,
            target_coverage_days=15,
        )
    )
    # 10 usable + 50 expired (must NOT count!) + 25 pending PO
    db_session.add_all([
        InventoryBatch(
            facility_id=fac_a.id,
            medicine_id=med.id,
            batch_number="USABLE-01",
            available_quantity=10,
            initial_quantity=10,
            manufacturing_date=today - timedelta(days=30),
            expiry_date=today + timedelta(days=90),
            status=BatchStatus.ACTIVE.value,
        ),
        InventoryBatch(
            facility_id=fac_a.id,
            medicine_id=med.id,
            batch_number="EXPIRED-01",
            available_quantity=50,
            initial_quantity=50,
            manufacturing_date=today - timedelta(days=200),
            expiry_date=today - timedelta(days=5),
            status=BatchStatus.EXPIRED.value,
        ),
        PurchaseOrder(
            po_number="PO-TEST-1",
            facility_id=fac_a.id,
            medicine_id=med.id,
            supplier_id=sample_world["supplier"].id,
            quantity_ordered=25,
            order_date=today - timedelta(days=1),
            expected_delivery_date=today + timedelta(days=2),
            status=PurchaseOrderStatus.PENDING.value,
        ),
    ])
    # Demand = 4/day -> 15-day demand = 60 + safety 10 = 70 target.
    # Projected supply = 10 usable + 25 PO = 35 -> Required = 70 - 35 = 35
    for d in range(10, 0, -1):
        db_session.add(
            ConsumptionRecord(
                facility_id=fac_a.id,
                medicine_id=med.id,
                quantity_consumed=4,
                consumption_date=today - timedelta(days=d),
            )
        )
    db_session.commit()

    recs = get_procurement_recommendations(db_session, facility_id=fac_a.id, medicine_id=med.id, ref_date=today)
    assert len(recs) == 1
    assert recs[0].current_usable_stock == 10
    assert recs[0].pending_po_quantity == 25
    assert recs[0].recommended_quantity == 35


def test_random_forest_chronological_validation_with_long_history(db_session, sample_world):
    today = sample_world["today"]
    fac_a = sample_world["fac_a"]
    med = sample_world["med"]

    for d in range(45, 0, -1):
        c_date = today - timedelta(days=d)
        qty = 6 if c_date.weekday() < 5 else 3
        db_session.add(
            ConsumptionRecord(
                facility_id=fac_a.id,
                medicine_id=med.id,
                quantity_consumed=qty,
                consumption_date=c_date,
            )
        )
    db_session.commit()

    fc = compute_forecast(db_session, fac_a.id, med.id, horizon_days=14, ref_date=today)
    assert fc.is_baseline_estimate is False
    assert fc.data_points_count >= 45
    assert fc.metrics["mae"] is not None
    assert len([p for p in fc.series if p.actual is None]) == 14
