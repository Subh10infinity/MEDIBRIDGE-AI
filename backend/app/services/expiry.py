from collections import defaultdict
from datetime import date
from typing import Dict, List, Optional, Tuple

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.domain import BatchStatus, Facility, InventoryBatch, Medicine
from app.schemas.schemas import ExpiryRiskRead
from app.services.forecasting import compute_forecast, preload_daily_series_map


def get_expiry_risks(
    db: Session,
    facility_id: Optional[int] = None,
    medicine_id: Optional[int] = None,
    only_at_risk: bool = False,
    ref_date: Optional[date] = None,
) -> List[ExpiryRiskRead]:
    """
    Evaluate batch-level expiry risk using FEFO consumption sequencing.
    Ensures earlier-expiring batches are consumed first before allocating
    remaining forecast demand to later-expiring batches of the same medicine.
    """
    today = ref_date or date.today()
    settings = get_settings()

    facilities = {f.id: f for f in db.scalars(select(Facility)).all()}
    medicines = {m.id: m for m in db.scalars(select(Medicine)).all()}

    stmt = (
        select(InventoryBatch)
        .where(
            InventoryBatch.available_quantity > 0,
            InventoryBatch.status.in_([BatchStatus.ACTIVE.value, BatchStatus.EXPIRED.value]),
        )
        .order_by(InventoryBatch.expiry_date.asc(), InventoryBatch.id.asc())
    )
    if facility_id is not None:
        stmt = stmt.where(InventoryBatch.facility_id == facility_id)
    if medicine_id is not None:
        stmt = stmt.where(InventoryBatch.medicine_id == medicine_id)

    batches = db.scalars(stmt).all()

    grouped: Dict[Tuple[int, int], List[InventoryBatch]] = defaultdict(list)
    for b in batches:
        grouped[(b.facility_id, b.medicine_id)].append(b)

    results: List[ExpiryRiskRead] = []
    series_map = preload_daily_series_map(
        db, facility_id=facility_id, medicine_id=medicine_id, ref_date=today
    )

    for (fac_id, med_id), group_batches in grouped.items():
        fac = facilities.get(fac_id)
        med = medicines.get(med_id)
        if not fac or not med:
            continue

        pair_series = series_map.get((fac_id, med_id))
        adc = float(pair_series.sum() / len(pair_series)) if (pair_series is not None and len(pair_series) > 0) else 0.0
        forecast = compute_forecast(
            db,
            fac_id,
            med_id,
            horizon_days=30,
            ref_date=today,
            preloaded_series=pair_series if pair_series is not None else pd.Series(dtype=float),
            facility_name_override=fac.name,
            medicine_meta_override=(med.name, med.strength, med.dosage_form),
        )
        forecast_daily = forecast.average_daily_forecast if forecast.average_daily_forecast > 0 else adc

        # Track cumulative FEFO consumption day-offset across active non-expired batches
        day_cursor = 0.0

        for batch in group_batches:
            days_until_expiry = (batch.expiry_date - today).days

            if days_until_expiry < 0 or batch.status == BatchStatus.EXPIRED.value:
                units_at_risk = batch.available_quantity
                expected_consumed = 0.0
                risk_level = "Critical"
                action = "Flag batch for authorised quarantine & disposal review (expired — never transfer)"
                explanation = (
                    f"Batch {batch.batch_number} ({batch.available_quantity} units) expired "
                    f"{abs(days_until_expiry)} day(s) ago on {batch.expiry_date.isoformat()}. "
                    "Unsuitable for clinical use or redistribution."
                )
            else:
                if days_until_expiry <= day_cursor or forecast_daily <= 0:
                    expected_consumed = 0.0
                else:
                    window_days = float(days_until_expiry) - day_cursor
                    max_consumable = forecast_daily * window_days
                    expected_consumed = min(float(batch.available_quantity), max_consumable)
                    day_cursor += expected_consumed / forecast_daily

                units_at_risk = max(0, int(round(batch.available_quantity - expected_consumed)))

                if units_at_risk > 0 and days_until_expiry <= 15:
                    risk_level = "Critical"
                    action = "Consider immediate redistribution to high-demand facility; enforce FEFO"
                elif units_at_risk > 0 and days_until_expiry <= settings.EXPIRY_WARNING_DAYS:
                    risk_level = "High"
                    action = "Consider redistribution to another facility & review procurement orders"
                elif units_at_risk > 0:
                    risk_level = "Medium"
                    action = "Prioritise consumption using FEFO & review upcoming purchase orders"
                elif days_until_expiry <= settings.EXPIRY_WARNING_DAYS:
                    risk_level = "Medium"
                    action = "Prioritise consumption using FEFO"
                else:
                    risk_level = "Low"
                    action = "Standard FEFO rotation"

                explanation = (
                    f"Batch {batch.batch_number} at {fac.name} holds {batch.available_quantity} units "
                    f"with {days_until_expiry} day(s) until expiry ({batch.expiry_date.isoformat()}). "
                    f"Under FEFO rotation at {forecast_daily:.2f} units/day, expected consumption before expiry "
                    f"is {expected_consumed:.1f} units, leaving {units_at_risk} unit(s) at risk."
                )

            if only_at_risk and units_at_risk == 0 and risk_level == "Low":
                continue

            wastage_val = round(units_at_risk * med.unit_cost, 2)
            results.append(
                ExpiryRiskRead(
                    batch_id=batch.id,
                    batch_number=batch.batch_number,
                    facility_id=fac_id,
                    facility_name=fac.name,
                    medicine_id=med_id,
                    medicine_name=med.name,
                    strength=med.strength,
                    dosage_form=med.dosage_form,
                    available_quantity=batch.available_quantity,
                    expiry_date=batch.expiry_date,
                    days_until_expiry=days_until_expiry,
                    forecast_daily_consumption=round(forecast_daily, 2),
                    expected_consumption_before_expiry=round(expected_consumed, 2),
                    estimated_units_at_risk=units_at_risk,
                    potential_wastage_value=wastage_val,
                    risk_level=risk_level,
                    recommended_action=action,
                    explanation=explanation,
                )
            )

    risk_rank = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}
    results.sort(
        key=lambda r: (
            risk_rank.get(r.risk_level, 9),
            -r.estimated_units_at_risk,
            r.days_until_expiry,
        )
    )
    return results
