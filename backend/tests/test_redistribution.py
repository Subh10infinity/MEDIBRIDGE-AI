from datetime import timedelta

import pytest
from fastapi import HTTPException

from app.models.domain import (
    BatchStatus,
    ConsumptionRecord,
    FacilityMedicinePolicy,
    InventoryBatch,
    TransferStatus,
)
from app.services.redistribution import (
    approve_transfer_proposal,
    complete_transfer_proposal,
    generate_redistribution_proposals,
)


def _seed_pair(db, fac, med, supplier, stock, adc, safety, lead_time, today, exp_days=90, batch_status=BatchStatus.ACTIVE.value):
    db.add(
        FacilityMedicinePolicy(
            facility_id=fac.id,
            medicine_id=med.id,
            supplier_id=supplier.id,
            safety_stock=safety,
            lead_time_days=lead_time,
            min_order_quantity=10,
            target_coverage_days=14,
        )
    )
    db.add(
        InventoryBatch(
            facility_id=fac.id,
            medicine_id=med.id,
            batch_number=f"B-{fac.code}-{exp_days}",
            available_quantity=stock,
            initial_quantity=stock,
            manufacturing_date=today - timedelta(days=60),
            expiry_date=today + timedelta(days=exp_days),
            status=batch_status,
        )
    )
    for d in range(10, 0, -1):
        db.add(
            ConsumptionRecord(
                facility_id=fac.id,
                medicine_id=med.id,
                quantity_consumed=adc,
                consumption_date=today - timedelta(days=d),
            )
        )


def test_donor_surplus_safety_stock_and_transfer_workflow(db_session, sample_world):
    today = sample_world["today"]
    fac_a = sample_world["fac_a"]
    fac_b = sample_world["fac_b"]
    med = sample_world["med"]
    sup = sample_world["supplier"]

    # fac_a needs 3*6 - 5 = 13 units; fac_b has 80 stock (safety 15 + 2*6 = 27 retained -> 53 surplus)
    _seed_pair(db_session, fac_a, med, sup, stock=5, adc=3, safety=5, lead_time=6, today=today)
    _seed_pair(db_session, fac_b, med, sup, stock=80, adc=2, safety=15, lead_time=6, today=today)
    db_session.commit()

    proposals = generate_redistribution_proposals(db_session, user=sample_world["admin"], medicine_id=med.id, ref_date=today)
    assert len(proposals) == 1
    p = proposals[0]
    assert p.source_facility_id == fac_b.id
    assert p.destination_facility_id == fac_a.id
    assert p.recommended_quantity == 13
    assert p.status == TransferStatus.PROPOSED.value

    # Duplicate generation must NOT create duplicate active proposals
    dup_proposals = generate_redistribution_proposals(db_session, user=sample_world["admin"], medicine_id=med.id, ref_date=today)
    assert len(dup_proposals) == 0

    # Approve and complete
    approved = approve_transfer_proposal(db_session, p.id, sample_world["admin"], ref_date=today)
    assert approved.status == TransferStatus.APPROVED.value

    # Duplicate approval must fail with 409
    with pytest.raises(HTTPException) as exc_info:
        approve_transfer_proposal(db_session, p.id, sample_world["admin"], ref_date=today)
    assert exc_info.value.status_code == 409

    completed = complete_transfer_proposal(db_session, p.id, sample_world["admin"], ref_date=today)
    assert completed.status == TransferStatus.COMPLETED.value
    assert completed.expected_source_stock_after == 67
    assert completed.expected_destination_stock_after == 18


def test_expired_batch_transfer_rejected_and_no_feasible_donor(db_session, sample_world):
    today = sample_world["today"]
    fac_a = sample_world["fac_a"]
    fac_b = sample_world["fac_b"]
    med = sample_world["med"]
    sup = sample_world["supplier"]

    # fac_a in shortage; fac_b only holds an EXPIRED batch
    _seed_pair(db_session, fac_a, med, sup, stock=3, adc=3, safety=5, lead_time=6, today=today)
    _seed_pair(
        db_session,
        fac_b,
        med,
        sup,
        stock=100,
        adc=1,
        safety=10,
        lead_time=6,
        today=today,
        exp_days=-2,
        batch_status=BatchStatus.EXPIRED.value,
    )
    db_session.commit()

    proposals = generate_redistribution_proposals(db_session, user=sample_world["admin"], medicine_id=med.id, ref_date=today)
    assert len(proposals) == 0


def test_insufficient_donor_surplus_respects_safety_stock(db_session, sample_world):
    today = sample_world["today"]
    fac_a = sample_world["fac_a"]
    fac_b = sample_world["fac_b"]
    med = sample_world["med"]
    sup = sample_world["supplier"]

    # fac_b has 20 stock, safety 15, demand 2*6=12 -> retained 27 > 20 -> 0 transferable surplus
    _seed_pair(db_session, fac_a, med, sup, stock=4, adc=3, safety=5, lead_time=6, today=today)
    _seed_pair(db_session, fac_b, med, sup, stock=20, adc=2, safety=15, lead_time=6, today=today)
    db_session.commit()

    proposals = generate_redistribution_proposals(db_session, user=sample_world["admin"], medicine_id=med.id, ref_date=today)
    assert len(proposals) == 0


def test_transportation_time_validation_blocks_slow_remote_donor(db_session, sample_world):
    today = sample_world["today"]
    fac_a = sample_world["fac_a"]
    fac_c = sample_world["fac_c"]  # ~1700 km away in Delhi -> ~39 hrs -> 2 days
    med = sample_world["med"]
    sup = sample_world["supplier"]

    # fac_a has lead_time=1 and stock=2 (will stock out faster than remote transport)
    _seed_pair(db_session, fac_a, med, sup, stock=2, adc=3, safety=5, lead_time=1, today=today)
    _seed_pair(db_session, fac_c, med, sup, stock=100, adc=1, safety=10, lead_time=1, today=today)
    db_session.commit()

    proposals = generate_redistribution_proposals(db_session, user=sample_world["admin"], medicine_id=med.id, ref_date=today)
    assert len(proposals) == 0
