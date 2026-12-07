from datetime import date, datetime, timedelta, timezone
import math
from typing import Dict, List, Optional, Tuple
import uuid

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.cache import intelligence_cache
from app.models.domain import (
    BatchStatus,
    Facility,
    FacilityMedicinePolicy,
    InventoryBatch,
    Medicine,
    TransferItem,
    TransferProposal,
    TransferStatus,
    User,
)
from app.schemas.schemas import TransferItemRead, TransferProposalRead
from app.services.inventory_service import record_audit_log
from app.services.stockout import get_stockout_alerts


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate great-circle distance between two coordinates in kilometers."""
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    return round(2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a)), 2)


def estimate_transport_hours(distance_km: float) -> float:
    """Estimate road transport + dispatch handling time in hours."""
    return round(max(1.0, (distance_km / 45.0) + 1.0), 2)


def _get_committed_quantities(db: Session) -> Tuple[Dict[Tuple[int, int], int], Dict[Tuple[int, int], int], set]:
    """
    Compute committed outgoing and incoming quantities from active proposals
    to prevent double-counting donor stock or generating duplicate proposals.
    """
    active = db.scalars(
        select(TransferProposal).where(
            TransferProposal.status.in_(
                [
                    TransferStatus.PROPOSED.value,
                    TransferStatus.APPROVED.value,
                    TransferStatus.IN_TRANSIT.value,
                ]
            )
        )
    ).all()

    committed_out: Dict[Tuple[int, int], int] = {}
    committed_in: Dict[Tuple[int, int], int] = {}
    active_pairs = set()

    for tr in active:
        out_k = (tr.source_facility_id, tr.medicine_id)
        in_k = (tr.destination_facility_id, tr.medicine_id)
        committed_out[out_k] = committed_out.get(out_k, 0) + tr.recommended_quantity
        committed_in[in_k] = committed_in.get(in_k, 0) + tr.recommended_quantity
        active_pairs.add((tr.source_facility_id, tr.destination_facility_id, tr.medicine_id))

    return committed_out, committed_in, active_pairs


def _preload_usable_stock_map(db: Session, today: date) -> Dict[Tuple[int, int], int]:
    rows = db.execute(
        select(
            InventoryBatch.facility_id,
            InventoryBatch.medicine_id,
            func.sum(InventoryBatch.available_quantity).label("qty"),
        )
        .where(
            InventoryBatch.status == BatchStatus.ACTIVE.value,
            InventoryBatch.expiry_date >= today,
            InventoryBatch.available_quantity > 0,
        )
        .group_by(InventoryBatch.facility_id, InventoryBatch.medicine_id)
    ).all()
    return {(r.facility_id, r.medicine_id): int(r.qty or 0) for r in rows}


def _serialize_proposal(
    db: Session,
    proposal: TransferProposal,
    facilities: Optional[Dict[int, Facility]] = None,
    medicines: Optional[Dict[int, Medicine]] = None,
    usable_map: Optional[Dict[Tuple[int, int], int]] = None,
    ref_date: Optional[date] = None,
) -> TransferProposalRead:
    today = ref_date or date.today()
    fac_map = facilities or {f.id: f for f in db.scalars(select(Facility)).all()}
    med_map = medicines or {m.id: m for m in db.scalars(select(Medicine)).all()}

    src_fac = fac_map.get(proposal.source_facility_id)
    dst_fac = fac_map.get(proposal.destination_facility_id)
    med = med_map.get(proposal.medicine_id)

    if usable_map is not None:
        src_usable = usable_map.get((proposal.source_facility_id, proposal.medicine_id), 0)
        dst_usable = usable_map.get((proposal.destination_facility_id, proposal.medicine_id), 0)
    else:
        src_usable = sum(
            b.available_quantity
            for b in db.scalars(
                select(InventoryBatch).where(
                    InventoryBatch.facility_id == proposal.source_facility_id,
                    InventoryBatch.medicine_id == proposal.medicine_id,
                    InventoryBatch.status == BatchStatus.ACTIVE.value,
                    InventoryBatch.expiry_date >= today,
                )
            ).all()
        )
        dst_usable = sum(
            b.available_quantity
            for b in db.scalars(
                select(InventoryBatch).where(
                    InventoryBatch.facility_id == proposal.destination_facility_id,
                    InventoryBatch.medicine_id == proposal.medicine_id,
                    InventoryBatch.status == BatchStatus.ACTIVE.value,
                    InventoryBatch.expiry_date >= today,
                )
            ).all()
        )

    if proposal.status == TransferStatus.COMPLETED.value:
        src_after = src_usable
        dst_after = dst_usable
    elif proposal.status == TransferStatus.REJECTED.value:
        src_after = src_usable
        dst_after = dst_usable
    else:
        src_after = max(0, src_usable - proposal.recommended_quantity)
        dst_after = dst_usable + proposal.recommended_quantity

    return TransferProposalRead(
        id=proposal.id,
        proposal_code=proposal.proposal_code,
        source_facility_id=proposal.source_facility_id,
        source_facility_name=src_fac.name if src_fac else f"Facility {proposal.source_facility_id}",
        destination_facility_id=proposal.destination_facility_id,
        destination_facility_name=dst_fac.name if dst_fac else f"Facility {proposal.destination_facility_id}",
        medicine_id=proposal.medicine_id,
        medicine_name=med.name if med else f"Medicine {proposal.medicine_id}",
        strength=med.strength if med else "",
        dosage_form=med.dosage_form if med else "",
        status=proposal.status,
        recommended_quantity=proposal.recommended_quantity,
        distance_km=proposal.distance_km,
        estimated_transport_hours=proposal.estimated_transport_hours,
        estimated_delivery_date=proposal.estimated_delivery_date,
        reason=proposal.reason,
        validation_summary=proposal.validation_summary,
        optimization_score=proposal.optimization_score,
        expected_source_stock_after=src_after,
        expected_destination_stock_after=dst_after,
        items=[TransferItemRead.model_validate(item) for item in proposal.items],
        created_at=proposal.created_at,
        approved_at=proposal.approved_at,
    )


def list_transfer_proposals(
    db: Session,
    status_filter: Optional[str] = None,
    facility_id: Optional[int] = None,
    medicine_id: Optional[int] = None,
    ref_date: Optional[date] = None,
) -> List[TransferProposalRead]:
    """List transfer proposals with optional filters."""
    stmt = (
        select(TransferProposal)
        .options(selectinload(TransferProposal.items))
        .order_by(TransferProposal.created_at.desc(), TransferProposal.id.desc())
    )
    if status_filter:
        stmt = stmt.where(TransferProposal.status == status_filter)
    if facility_id is not None:
        stmt = stmt.where(
            (TransferProposal.source_facility_id == facility_id)
            | (TransferProposal.destination_facility_id == facility_id)
        )
    if medicine_id is not None:
        stmt = stmt.where(TransferProposal.medicine_id == medicine_id)

    proposals = db.scalars(stmt).all()
    fac_map = {f.id: f for f in db.scalars(select(Facility)).all()}
    med_map = {m.id: m for m in db.scalars(select(Medicine)).all()}
    usable_map = _preload_usable_stock_map(db, today=ref_date or date.today())
    return [
        _serialize_proposal(db, p, fac_map, med_map, usable_map=usable_map, ref_date=ref_date)
        for p in proposals
    ]


def generate_redistribution_proposals(
    db: Session,
    user: Optional[User] = None,
    medicine_id: Optional[int] = None,
    ref_date: Optional[date] = None,
) -> List[TransferProposalRead]:
    """
    Run constrained donor-recipient matching and generate validated transfer proposals.
    Evaluates all 10 constraints: medicine compatibility, donor stock, donor safety stock,
    recipient demand, recipient stockout date, batch expiry, transport time, distance,
    storage requirements, and existing pending transfer requests.
    """
    today = ref_date or date.today()
    facilities = {f.id: f for f in db.scalars(select(Facility)).all()}
    medicines = {m.id: m for m in db.scalars(select(Medicine)).all()}
    policies = {
        (p.facility_id, p.medicine_id): p for p in db.scalars(select(FacilityMedicinePolicy)).all()
    }

    all_alerts = get_stockout_alerts(db, medicine_id=medicine_id, include_low=True, ref_date=today)
    committed_out, committed_in, active_pairs = _get_committed_quantities(db)

    # Group alerts by medicine_id
    by_medicine: Dict[int, List] = {}
    for alert in all_alerts:
        by_medicine.setdefault(alert.medicine_id, []).append(alert)

    # Preload valid active non-expired batches
    batch_stmt = (
        select(InventoryBatch)
        .where(
            InventoryBatch.status == BatchStatus.ACTIVE.value,
            InventoryBatch.expiry_date > today,
            InventoryBatch.available_quantity > 0,
        )
        .order_by(InventoryBatch.expiry_date.asc(), InventoryBatch.id.asc())
    )
    if medicine_id is not None:
        batch_stmt = batch_stmt.where(InventoryBatch.medicine_id == medicine_id)
    all_batches = db.scalars(batch_stmt).all()

    batch_map: Dict[Tuple[int, int], List[InventoryBatch]] = {}
    for b in all_batches:
        batch_map.setdefault((b.facility_id, b.medicine_id), []).append(b)

    created_proposals: List[TransferProposal] = []

    for med_id, alerts in by_medicine.items():
        med = medicines.get(med_id)
        if not med:
            continue

        recipients = []
        donors = []

        for a in alerts:
            fac = facilities.get(a.facility_id)
            if not fac:
                continue

            # Storage compatibility check for recipients needing refrigerated goods
            if "refrigerated" in med.storage_requirement.lower() and not fac.cold_chain_capable:
                continue

            policy = policies.get((a.facility_id, med_id))
            safety_stock = policy.safety_stock if policy else a.safety_stock
            lead_time_days = policy.lead_time_days if policy else a.supplier_lead_time_days

            # Recipient identification: projected shortage before replenishment arrives
            is_shortage = (
                a.risk_level in {"Critical", "High"}
                or (a.days_of_stock is not None and a.days_of_stock < lead_time_days)
            )
            if is_shortage and a.forecast_daily_consumption > 0:
                lead_time_target = math.ceil(a.forecast_daily_consumption * lead_time_days)
                # Include already committed incoming transfers (not double-counted with stock)
                already_incoming = a.confirmed_incoming_transfer
                # Also subtract PROPOSED incoming so we don't duplicate proposals
                total_pending_in = committed_in.get((a.facility_id, med_id), 0)
                pending_po = a.pending_po_quantity if a.can_procurement_arrive_in_time else 0
                deficit = max(0, lead_time_target - (a.usable_stock + max(already_incoming, total_pending_in) + pending_po))
                if deficit > 0:
                    recipients.append(
                        {
                            "alert": a,
                            "facility": fac,
                            "deficit": deficit,
                            "urgency": 3.0 if a.risk_level == "Critical" else 2.0,
                        }
                    )
                continue

            # Donor identification: surplus above projected lead-time requirements + safety stock
            lead_time_buffer = math.ceil(a.forecast_daily_consumption * lead_time_days)
            retained_required = safety_stock + lead_time_buffer
            already_committed_out = committed_out.get((a.facility_id, med_id), 0)
            raw_surplus = max(0, a.usable_stock - already_committed_out - retained_required)

            if raw_surplus > 0:
                # Check earliest safe batch expiry bonus (prefer utilizing soon-expiring surplus)
                fac_batches = batch_map.get((a.facility_id, med_id), [])
                if fac_batches:
                    nearest_days = (fac_batches[0].expiry_date - today).days
                    expiry_bonus = max(0.0, (60.0 - min(60, nearest_days)) / 60.0)
                    donors.append(
                        {
                            "alert": a,
                            "facility": fac,
                            "surplus": raw_surplus,
                            "batches": fac_batches,
                            "expiry_bonus": expiry_bonus,
                        }
                    )

        if not recipients or not donors:
            continue

        # Build feasible edges and optimize via MILP (with greedy fallback)
        n_d = len(donors)
        n_r = len(recipients)
        edge_info: Dict[Tuple[int, int], Dict] = {}

        for di, d in enumerate(donors):
            for ri, r in enumerate(recipients):
                src_fac = d["facility"]
                dst_fac = r["facility"]
                if src_fac.id == dst_fac.id:
                    continue
                if (src_fac.id, dst_fac.id, med_id) in active_pairs:
                    continue

                dist_km = haversine_km(src_fac.latitude, src_fac.longitude, dst_fac.latitude, dst_fac.longitude)
                transport_hours = estimate_transport_hours(dist_km)
                delivery_days = max(1, math.ceil(transport_hours / 24.0))
                delivery_date = today + timedelta(days=delivery_days)

                # Validate delivery arrives faster than procurement AND before recipient runs out
                r_dos = r["alert"].days_of_stock if r["alert"].days_of_stock is not None else 0.0
                if delivery_days >= r["alert"].supplier_lead_time_days:
                    continue
                if r_dos >= 1.0 and delivery_days > math.ceil(r_dos):
                    continue

                # Validate donor has batches that won't expire before delivery + 3 days clinical buffer
                valid_batches = [
                    b for b in d["batches"] if b.expiry_date >= delivery_date + timedelta(days=3)
                ]
                valid_batch_qty = sum(b.available_quantity for b in valid_batches)
                max_edge_qty = min(d["surplus"], r["deficit"], valid_batch_qty)
                if max_edge_qty <= 0:
                    continue

                score = (r["urgency"] * 100.0) + (d["expiry_bonus"] * 15.0) - (dist_km * 0.1)
                edge_info[(di, ri)] = {
                    "dist_km": dist_km,
                    "transport_hours": transport_hours,
                    "delivery_date": delivery_date,
                    "valid_batches": valid_batches,
                    "max_qty": max_edge_qty,
                    "score": round(score, 2),
                }

        if not edge_info:
            continue

        edges = list(edge_info.keys())
        n_vars = len(edges)
        allocations: Dict[Tuple[int, int], int] = {}

        # Solve constrained integer LP using SciPy HiGHS MILP solver
        try:
            c = np.array([-edge_info[e]["score"] for e in edges], dtype=float)
            integrality = np.ones(n_vars, dtype=int)
            ub = np.array([edge_info[e]["max_qty"] for e in edges], dtype=float)
            lb = np.zeros(n_vars, dtype=float)

            rows_a = []
            ubs_a = []
            # Donor capacity constraints
            for di, d in enumerate(donors):
                row = np.zeros(n_vars, dtype=float)
                for idx, (e_di, _) in enumerate(edges):
                    if e_di == di:
                        row[idx] = 1.0
                if np.any(row):
                    rows_a.append(row)
                    ubs_a.append(float(d["surplus"]))

            # Recipient demand constraints
            for ri, r in enumerate(recipients):
                row = np.zeros(n_vars, dtype=float)
                for idx, (_, e_ri) in enumerate(edges):
                    if e_ri == ri:
                        row[idx] = 1.0
                if np.any(row):
                    rows_a.append(row)
                    ubs_a.append(float(r["deficit"]))

            constraints = LinearConstraint(np.array(rows_a), -np.inf, np.array(ubs_a))
            result = milp(c=c, integrality=integrality, bounds=Bounds(lb, ub), constraints=constraints)
            if result.success and result.x is not None:
                for idx, e in enumerate(edges):
                    qty = int(round(result.x[idx]))
                    if qty > 0:
                        allocations[e] = qty
        except Exception:
            allocations = {}

        # Greedy fallback if MILP did not populate
        if not allocations:
            donor_rem = {di: d["surplus"] for di, d in enumerate(donors)}
            recip_rem = {ri: r["deficit"] for ri, r in enumerate(recipients)}
            for e in sorted(edges, key=lambda k: edge_info[k]["score"], reverse=True):
                di, ri = e
                qty = min(donor_rem[di], recip_rem[ri], edge_info[e]["max_qty"])
                if qty > 0:
                    allocations[e] = qty
                    donor_rem[di] -= qty
                    recip_rem[ri] -= qty

        # Materialize TransferProposal + FEFO batch TransferItem records
        for (di, ri), qty in allocations.items():
            d = donors[di]
            r = recipients[ri]
            info = edge_info[(di, ri)]

            # Select specific donor batches (FEFO order, non-expired)
            rem = qty
            selected_items: List[Tuple[InventoryBatch, int]] = []
            for batch in info["valid_batches"]:
                if rem <= 0:
                    break
                take = min(batch.available_quantity, rem)
                if take > 0:
                    selected_items.append((batch, take))
                    rem -= take

            if rem > 0 or not selected_items:
                continue

            src_fac = d["facility"]
            dst_fac = r["facility"]
            r_alert = r["alert"]
            d_alert = d["alert"]
            code = f"TR-{today.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"

            reason = (
                f"{dst_fac.name} faces {r_alert.risk_level} stockout risk for {med.name} {med.strength} "
                f"({r_alert.usable_stock} units, ~{r_alert.days_of_stock} days coverage vs "
                f"{r_alert.supplier_lead_time_days}-day supplier lead time). "
                f"{src_fac.name} holds {d_alert.usable_stock} units (safety stock {d_alert.safety_stock}), "
                f"providing {d['surplus']} transferable surplus units."
            )
            validation = (
                f"Validated: Medicine SKU & cold-chain ({med.storage_requirement}) compatible; "
                f"donor retains {d_alert.usable_stock - qty} units (>= safety stock {d_alert.safety_stock}); "
                f"batches valid beyond delivery date {info['delivery_date'].isoformat()}; "
                f"distance {info['dist_km']} km (~{info['transport_hours']} hrs)."
            )

            proposal = TransferProposal(
                proposal_code=code,
                source_facility_id=src_fac.id,
                destination_facility_id=dst_fac.id,
                medicine_id=med_id,
                status=TransferStatus.PROPOSED.value,
                recommended_quantity=qty,
                distance_km=info["dist_km"],
                estimated_transport_hours=info["transport_hours"],
                estimated_delivery_date=info["delivery_date"],
                reason=reason,
                validation_summary=validation,
                optimization_score=info["score"],
                created_by_user_id=user.id if user else None,
            )
            db.add(proposal)
            db.flush()

            for batch, take in selected_items:
                db.add(
                    TransferItem(
                        transfer_proposal_id=proposal.id,
                        batch_id=batch.id,
                        batch_number=batch.batch_number,
                        quantity=take,
                        expiry_date=batch.expiry_date,
                    )
                )

            created_proposals.append(proposal)
            active_pairs.add((src_fac.id, dst_fac.id, med_id))

    if created_proposals:
        record_audit_log(
            db=db,
            user=user,
            action="REDISTRIBUTION_PROPOSALS_GENERATED",
            resource_type="transfer_proposal",
            resource_id=str(len(created_proposals)),
            details=f"Generated {len(created_proposals)} constrained transfer proposal(s).",
        )
        db.commit()
        for p in created_proposals:
            db.refresh(p)
        intelligence_cache.clear()

    return [_serialize_proposal(db, p, facilities, medicines, ref_date=today) for p in created_proposals]


def approve_transfer_proposal(
    db: Session,
    proposal_id: int,
    user: User,
    complete_immediately: bool = False,
    ref_date: Optional[date] = None,
) -> TransferProposalRead:
    """
    Approve a PROPOSED transfer inside a database transaction, re-validating
    donor safety stock, batch expiry, and preventing duplicate/concurrent approval.
    """
    today = ref_date or date.today()
    proposal = db.get(TransferProposal, proposal_id)
    if not proposal:
        from fastapi import HTTPException, status
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transfer proposal not found")

    if proposal.status != TransferStatus.PROPOSED.value:
        from fastapi import HTTPException, status
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot approve transfer in status '{proposal.status}'. Only PROPOSED transfers can be approved.",
        )

    # Re-validate donor batches and donor safety stock atomically
    donor_batches = db.scalars(
        select(InventoryBatch).where(
            InventoryBatch.facility_id == proposal.source_facility_id,
            InventoryBatch.medicine_id == proposal.medicine_id,
            InventoryBatch.status == BatchStatus.ACTIVE.value,
            InventoryBatch.expiry_date >= today,
        )
    ).all()
    donor_usable = sum(b.available_quantity for b in donor_batches)

    committed_other = sum(
        p.recommended_quantity
        for p in db.scalars(
            select(TransferProposal).where(
                TransferProposal.id != proposal.id,
                TransferProposal.source_facility_id == proposal.source_facility_id,
                TransferProposal.medicine_id == proposal.medicine_id,
                TransferProposal.status.in_([TransferStatus.APPROVED.value, TransferStatus.IN_TRANSIT.value]),
            )
        ).all()
    )

    policy = db.scalar(
        select(FacilityMedicinePolicy).where(
            FacilityMedicinePolicy.facility_id == proposal.source_facility_id,
            FacilityMedicinePolicy.medicine_id == proposal.medicine_id,
        )
    )
    donor_safety = policy.safety_stock if policy else 15

    if donor_usable - committed_other - proposal.recommended_quantity < donor_safety:
        from fastapi import HTTPException, status
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Approval blocked: donor usable stock ({donor_usable}) minus committed ({committed_other}) "
                f"and transfer ({proposal.recommended_quantity}) would drop below safety stock ({donor_safety})."
            ),
        )

    for item in proposal.items:
        batch = db.get(InventoryBatch, item.batch_id)
        if not batch or batch.status != BatchStatus.ACTIVE.value or batch.expiry_date < today:
            from fastapi import HTTPException, status
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Approval blocked: batch {item.batch_number} is expired or inactive.",
            )
        if batch.available_quantity < item.quantity:
            from fastapi import HTTPException, status
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Approval blocked: batch {item.batch_number} has only {batch.available_quantity} units left.",
            )

    proposal.status = TransferStatus.APPROVED.value
    proposal.approved_by_user_id = user.id
    proposal.approved_at = datetime.now(timezone.utc)

    record_audit_log(
        db=db,
        user=user,
        action="TRANSFER_APPROVED",
        resource_type="transfer_proposal",
        resource_id=str(proposal.id),
        facility_id=proposal.destination_facility_id,
        details=f"Approved {proposal.proposal_code} ({proposal.recommended_quantity} units).",
    )
    db.commit()
    db.refresh(proposal)
    intelligence_cache.clear()

    if complete_immediately:
        return complete_transfer_proposal(db, proposal_id, user, ref_date=today)

    return _serialize_proposal(db, proposal, ref_date=today)


def complete_transfer_proposal(
    db: Session,
    proposal_id: int,
    user: User,
    ref_date: Optional[date] = None,
) -> TransferProposalRead:
    """
    Complete an APPROVED or IN_TRANSIT transfer, atomically deducting donor batches
    and crediting destination facility inventory without double counting.
    """
    today = ref_date or date.today()
    proposal = db.get(TransferProposal, proposal_id)
    if not proposal:
        from fastapi import HTTPException, status
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transfer proposal not found")

    if proposal.status not in {TransferStatus.APPROVED.value, TransferStatus.IN_TRANSIT.value}:
        from fastapi import HTTPException, status
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot complete transfer in status '{proposal.status}'. Must be APPROVED or IN_TRANSIT.",
        )

    for item in proposal.items:
        src_batch = db.get(InventoryBatch, item.batch_id)
        if not src_batch or src_batch.available_quantity < item.quantity:
            from fastapi import HTTPException, status
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Insufficient stock in donor batch {item.batch_number} to complete transfer.",
            )
        if src_batch.expiry_date < today or src_batch.status == BatchStatus.EXPIRED.value:
            from fastapi import HTTPException, status
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot complete transfer with expired batch {item.batch_number}.",
            )

        src_batch.available_quantity -= item.quantity
        if src_batch.available_quantity == 0:
            src_batch.status = BatchStatus.DEPLETED.value

        dest_batch_number = f"{src_batch.batch_number}-TR{proposal.id}"
        dest_batch = db.scalar(
            select(InventoryBatch).where(
                InventoryBatch.facility_id == proposal.destination_facility_id,
                InventoryBatch.medicine_id == proposal.medicine_id,
                InventoryBatch.batch_number == dest_batch_number,
            )
        )
        if dest_batch:
            dest_batch.available_quantity += item.quantity
            dest_batch.status = BatchStatus.ACTIVE.value
        else:
            db.add(
                InventoryBatch(
                    facility_id=proposal.destination_facility_id,
                    medicine_id=proposal.medicine_id,
                    batch_number=dest_batch_number,
                    available_quantity=item.quantity,
                    initial_quantity=item.quantity,
                    manufacturing_date=src_batch.manufacturing_date,
                    expiry_date=src_batch.expiry_date,
                    storage_requirement=src_batch.storage_requirement,
                    status=BatchStatus.ACTIVE.value,
                )
            )

    proposal.status = TransferStatus.COMPLETED.value
    proposal.completed_at = datetime.now(timezone.utc)

    record_audit_log(
        db=db,
        user=user,
        action="TRANSFER_COMPLETED",
        resource_type="transfer_proposal",
        resource_id=str(proposal.id),
        facility_id=proposal.destination_facility_id,
        details=f"Completed {proposal.proposal_code}: transferred {proposal.recommended_quantity} units physically.",
    )
    db.commit()
    db.refresh(proposal)
    intelligence_cache.clear()
    return _serialize_proposal(db, proposal, ref_date=today)


def reject_transfer_proposal(
    db: Session,
    proposal_id: int,
    user: User,
    reason: Optional[str] = None,
    ref_date: Optional[date] = None,
) -> TransferProposalRead:
    """Reject a PROPOSED transfer proposal."""
    today = ref_date or date.today()
    proposal = db.get(TransferProposal, proposal_id)
    if not proposal:
        from fastapi import HTTPException, status
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transfer proposal not found")

    if proposal.status != TransferStatus.PROPOSED.value:
        from fastapi import HTTPException, status
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot reject transfer in status '{proposal.status}'.",
        )

    proposal.status = TransferStatus.REJECTED.value
    if reason:
        proposal.reason = f"{proposal.reason} [Rejected: {reason}]"

    record_audit_log(
        db=db,
        user=user,
        action="TRANSFER_REJECTED",
        resource_type="transfer_proposal",
        resource_id=str(proposal.id),
        facility_id=proposal.destination_facility_id,
        details=f"Rejected {proposal.proposal_code}. {reason or ''}".strip(),
    )
    db.commit()
    db.refresh(proposal)
    intelligence_cache.clear()
    return _serialize_proposal(db, proposal, ref_date=today)
