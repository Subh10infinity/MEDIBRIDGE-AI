from datetime import date, timedelta
import math
from typing import Dict, List, Optional, Tuple
import warnings

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.cache import intelligence_cache
from app.models.domain import ConsumptionRecord, Facility, Medicine
from app.schemas.schemas import ForecastPoint, ForecastResponse

_FEATURE_COLUMNS = [
    "lag_1",
    "lag_7",
    "rolling_mean_7",
    "rolling_mean_14",
    "rolling_std_7",
    "day_of_week",
    "doy_sin",
    "doy_cos",
    "trend_idx",
]


def preload_daily_series_map(
    db: Session,
    facility_id: Optional[int] = None,
    medicine_id: Optional[int] = None,
    ref_date: Optional[date] = None,
) -> Dict[Tuple[int, int], pd.Series]:
    """Load daily consumption series for multiple pairs in a single bulk query (avoids N+1)."""
    today = ref_date or date.today()
    stmt = (
        select(
            ConsumptionRecord.facility_id,
            ConsumptionRecord.medicine_id,
            ConsumptionRecord.consumption_date,
            func.sum(ConsumptionRecord.quantity_consumed).label("qty"),
        )
        .where(ConsumptionRecord.consumption_date <= today)
        .group_by(
            ConsumptionRecord.facility_id,
            ConsumptionRecord.medicine_id,
            ConsumptionRecord.consumption_date,
        )
        .order_by(ConsumptionRecord.consumption_date.asc())
    )
    if facility_id is not None:
        stmt = stmt.where(ConsumptionRecord.facility_id == facility_id)
    if medicine_id is not None:
        stmt = stmt.where(ConsumptionRecord.medicine_id == medicine_id)

    rows = db.execute(stmt).all()
    grouped: Dict[Tuple[int, int], Dict[pd.Timestamp, float]] = {}
    min_dates: Dict[Tuple[int, int], date] = {}
    max_dates: Dict[Tuple[int, int], date] = {}

    for r in rows:
        key = (r.facility_id, r.medicine_id)
        grouped.setdefault(key, {})[pd.Timestamp(r.consumption_date)] = float(r.qty)
        if key not in min_dates or r.consumption_date < min_dates[key]:
            min_dates[key] = r.consumption_date
        if key not in max_dates or r.consumption_date > max_dates[key]:
            max_dates[key] = r.consumption_date

    result: Dict[Tuple[int, int], pd.Series] = {}
    for key, raw_map in grouped.items():
        end_d = max_dates[key]
        full_idx = pd.date_range(start=min_dates[key], end=end_d, freq="D")
        result[key] = pd.Series([raw_map.get(ts, 0.0) for ts in full_idx], index=full_idx, dtype=float)
    return result


def _load_daily_consumption_series(
    db: Session,
    facility_id: int,
    medicine_id: int,
    ref_date: Optional[date] = None,
) -> pd.Series:
    """Load daily consumption aggregated by date and zero-fill gaps between observations."""
    today = ref_date or date.today()
    rows = db.execute(
        select(
            ConsumptionRecord.consumption_date,
            func.sum(ConsumptionRecord.quantity_consumed).label("qty"),
        )
        .where(
            ConsumptionRecord.facility_id == facility_id,
            ConsumptionRecord.medicine_id == medicine_id,
            ConsumptionRecord.consumption_date <= today,
        )
        .group_by(ConsumptionRecord.consumption_date)
        .order_by(ConsumptionRecord.consumption_date.asc())
    ).all()

    if not rows:
        return pd.Series(dtype=float)

    start_date = rows[0].consumption_date
    end_date = rows[-1].consumption_date
    full_idx = pd.date_range(start=start_date, end=end_date, freq="D")
    raw_map = {pd.Timestamp(r.consumption_date): float(r.qty) for r in rows}
    values = [raw_map.get(ts, 0.0) for ts in full_idx]
    return pd.Series(values, index=full_idx, dtype=float)


def _weighted_moving_average(values: np.ndarray, window: int = 14) -> float:
    """Compute exponentially/linearly recency-weighted moving average."""
    if len(values) == 0:
        return 0.0
    tail = values[-window:]
    weights = np.arange(1, len(tail) + 1, dtype=float)
    return float(np.dot(tail, weights) / weights.sum())


def _build_supervised_frame(series: pd.Series) -> pd.DataFrame:
    """Construct chronological lag, rolling, calendar, and seasonal features."""
    df = pd.DataFrame({"y": series.values}, index=series.index)
    df["lag_1"] = df["y"].shift(1)
    df["lag_7"] = df["y"].shift(7)
    df["rolling_mean_7"] = df["y"].shift(1).rolling(window=7, min_periods=1).mean()
    df["rolling_mean_14"] = df["y"].shift(1).rolling(window=14, min_periods=1).mean()
    df["rolling_std_7"] = df["y"].shift(1).rolling(window=7, min_periods=1).std().fillna(0.0)
    df["day_of_week"] = df.index.day_of_week.astype(float)
    doy = df.index.day_of_year.astype(float)
    df["doy_sin"] = np.sin(2.0 * np.pi * doy / 365.25)
    df["doy_cos"] = np.cos(2.0 * np.pi * doy / 365.25)
    df["trend_idx"] = np.arange(len(df), dtype=float)
    return df.dropna()


def _compute_regression_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, Optional[float]]:
    if len(y_true) == 0:
        return {"mae": None, "rmse": None, "wape": None}
    errors = y_true - y_pred
    mae = float(np.mean(np.abs(errors)))
    rmse = float(np.sqrt(np.mean(errors ** 2)))
    total_actual = float(np.sum(np.abs(y_true)))
    wape = float(np.sum(np.abs(errors)) / total_actual * 100.0) if total_actual > 0 else None
    return {
        "mae": round(mae, 3),
        "rmse": round(rmse, 3),
        "wape": round(wape, 2) if wape is not None else None,
    }


def _slice_forecast(base: ForecastResponse, horizon_days: int) -> ForecastResponse:
    """Slice a 30-day cached forecast down to a shorter horizon without re-fitting."""
    if horizon_days >= base.horizon_days:
        return base
    hist = [p for p in base.series if p.actual is not None]
    fut = [p for p in base.series if p.actual is None][:horizon_days]
    avg_d = float(np.mean([p.predicted for p in fut])) if fut else 0.0
    tot_d = float(np.sum([p.predicted for p in fut])) if fut else 0.0
    return base.model_copy(
        update={
            "horizon_days": horizon_days,
            "average_daily_forecast": round(avg_d, 2),
            "total_forecast_demand": round(tot_d, 2),
            "series": hist + fut,
        }
    )


def compute_forecast(
    db: Session,
    facility_id: int,
    medicine_id: int,
    horizon_days: int = 14,
    ref_date: Optional[date] = None,
    preloaded_series: Optional[pd.Series] = None,
    facility_name_override: Optional[str] = None,
    medicine_meta_override: Optional[Tuple[str, str, str]] = None,
) -> ForecastResponse:
    """
    Compute demand forecast for a facility and medicine using:
    - Weighted Moving Average (WMA) baseline
    - Scikit-learn RandomForestRegressor when sufficient chronological history exists (>= 21 days)
    Evaluated strictly with chronological holdout validation (no random split).
    Caches a 30-day base forecast per pair so 7/14/30-day views never re-train redundantly.
    """
    today = ref_date or date.today()
    compute_horizon = max(30, horizon_days)
    base_key = f"forecast:{facility_id}:{medicine_id}:{compute_horizon}:{today.isoformat()}"
    cached_base = intelligence_cache.get(base_key)
    if cached_base is not None:
        return _slice_forecast(cached_base, horizon_days)

    if facility_name_override is not None:
        fac_name = facility_name_override
    else:
        facility = db.get(Facility, facility_id)
        fac_name = facility.name if facility else f"Facility {facility_id}"

    if medicine_meta_override is not None:
        med_name, strength, dosage_form = medicine_meta_override
    else:
        medicine = db.get(Medicine, medicine_id)
        med_name = medicine.name if medicine else f"Medicine {medicine_id}"
        strength = medicine.strength if medicine else ""
        dosage_form = medicine.dosage_form if medicine else ""

    series = (
        preloaded_series
        if preloaded_series is not None
        else _load_daily_consumption_series(db, facility_id, medicine_id, ref_date=today)
    )
    n_points = len(series)

    # Case 1: Missing history
    if n_points == 0:
        future_points = [
            ForecastPoint(
                date=today + timedelta(days=i),
                actual=None,
                predicted=0.0,
                lower_bound=0.0,
                upper_bound=0.0,
            )
            for i in range(1, compute_horizon + 1)
        ]
        res = ForecastResponse(
            facility_id=facility_id,
            facility_name=fac_name,
            medicine_id=medicine_id,
            medicine_name=med_name,
            strength=strength,
            dosage_form=dosage_form,
            horizon_days=compute_horizon,
            model_used="Insufficient History Baseline",
            is_baseline_estimate=True,
            data_points_count=0,
            average_daily_forecast=0.0,
            total_forecast_demand=0.0,
            confidence_note="No historical consumption records available. Forecast defaults to 0.0 units/day until consumption is logged.",
            metrics={"mae": None, "rmse": None, "wape": None, "baseline_mae": None},
            series=future_points,
        )
        intelligence_cache.set(base_key, res)
        return _slice_forecast(res, horizon_days)

    values = series.values.astype(float)
    wma_daily = _weighted_moving_average(values, window=min(14, n_points))
    empirical_std = float(np.std(values[-min(30, n_points):])) if n_points > 1 else 0.0

    # Case 2: Short history (< 21 observations) -> Baseline Estimate (WMA)
    if n_points < 21:
        history_tail = series.iloc[-min(30, n_points):]
        # Simple 1-step chronological backtest on available points if >= 4
        bt_actuals, bt_preds = [], []
        if n_points >= 4:
            for idx in range(3, n_points):
                bt_preds.append(_weighted_moving_average(values[:idx], window=min(7, idx)))
                bt_actuals.append(values[idx])
        bt_metrics = _compute_regression_metrics(np.array(bt_actuals), np.array(bt_preds))

        points: List[ForecastPoint] = []
        for ts, actual_val in history_tail.items():
            points.append(
                ForecastPoint(
                    date=ts.date(),
                    actual=round(float(actual_val), 2),
                    predicted=round(wma_daily, 2),
                    lower_bound=round(max(0.0, wma_daily - 1.64 * empirical_std), 2),
                    upper_bound=round(wma_daily + 1.64 * empirical_std, 2),
                )
            )
        for step in range(1, compute_horizon + 1):
            f_date = today + timedelta(days=step)
            spread = 1.64 * empirical_std * math.sqrt(1.0 + step * 0.05)
            points.append(
                ForecastPoint(
                    date=f_date,
                    actual=None,
                    predicted=round(wma_daily, 2),
                    lower_bound=round(max(0.0, wma_daily - spread), 2),
                    upper_bound=round(wma_daily + spread, 2),
                )
            )

        res = ForecastResponse(
            facility_id=facility_id,
            facility_name=fac_name,
            medicine_id=medicine_id,
            medicine_name=med_name,
            strength=strength,
            dosage_form=dosage_form,
            horizon_days=compute_horizon,
            model_used="Weighted Moving Average (Baseline Estimate)",
            is_baseline_estimate=True,
            data_points_count=n_points,
            average_daily_forecast=round(wma_daily, 2),
            total_forecast_demand=round(wma_daily * compute_horizon, 2),
            confidence_note=(
                f"Baseline estimate from {n_points} day(s) of observations (< 21 days required for Random Forest ML). "
                "Uncertainty bounds reflect empirical sample standard deviation."
            ),
            metrics={
                "mae": bt_metrics["mae"],
                "rmse": bt_metrics["rmse"],
                "wape": bt_metrics["wape"],
                "baseline_mae": bt_metrics["mae"],
            },
            series=points,
        )
        intelligence_cache.set(base_key, res)
        return _slice_forecast(res, horizon_days)

    # Case 3: Sufficient history (>= 21 days) -> Chronological validation comparing WMA vs RandomForestRegressor
    supervised = _build_supervised_frame(series)
    test_size = min(14, max(5, len(supervised) // 5))
    train_df = supervised.iloc[:-test_size]
    test_df = supervised.iloc[-test_size:]

    # Baseline WMA rolling predictions on chronological test window
    baseline_preds = []
    test_start_pos = len(series) - len(test_df)
    for idx in range(test_start_pos, len(series)):
        baseline_preds.append(_weighted_moving_average(values[:idx], window=14))
    baseline_preds_arr = np.array(baseline_preds, dtype=float)
    y_test = test_df["y"].values
    baseline_metrics = _compute_regression_metrics(y_test, baseline_preds_arr)

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        rf = RandomForestRegressor(
            n_estimators=15,
            max_depth=5,
            min_samples_leaf=2,
            random_state=42,
        )
        rf.fit(train_df[_FEATURE_COLUMNS].values, train_df["y"].values)
        rf_test_preds = np.clip(rf.predict(test_df[_FEATURE_COLUMNS].values), 0.0, None)
        rf_metrics = _compute_regression_metrics(y_test, rf_test_preds)

        use_rf = (
            rf_metrics["mae"] is not None
            and baseline_metrics["mae"] is not None
            and rf_metrics["mae"] <= baseline_metrics["mae"] * 1.05
        )

        if use_rf:
            rf_full = RandomForestRegressor(
                n_estimators=15,
                max_depth=5,
                min_samples_leaf=2,
                random_state=42,
            )
            rf_full.fit(supervised[_FEATURE_COLUMNS].values, supervised["y"].values)
            residual_std = float(np.std(y_test - rf_test_preds)) if len(y_test) > 1 else empirical_std
            model_label = "Random Forest Regressor (Time-Series Validated)"
            selected_metrics = {
                "mae": rf_metrics["mae"],
                "rmse": rf_metrics["rmse"],
                "wape": rf_metrics["wape"],
                "baseline_mae": baseline_metrics["mae"],
                "baseline_rmse": baseline_metrics["rmse"],
                "validation_window_days": float(len(test_df)),
            }
        else:
            residual_std = float(np.std(y_test - baseline_preds_arr)) if len(y_test) > 1 else empirical_std
            model_label = "Weighted Moving Average (Outperformed ML on Holdout)"
            selected_metrics = {
                "mae": baseline_metrics["mae"],
                "rmse": baseline_metrics["rmse"],
                "wape": baseline_metrics["wape"],
                "baseline_mae": baseline_metrics["mae"],
                "rf_mae": rf_metrics["mae"],
                "validation_window_days": float(len(test_df)),
            }

    # Build recent historical points (last 30 days) with in-sample / holdout predictions
    points = []
    hist_window = min(30, n_points)
    hist_dates = series.index[-hist_window:]
    test_pred_map = {}
    for dt_idx, pred_val in zip(test_df.index, rf_test_preds if use_rf else baseline_preds_arr):
        test_pred_map[dt_idx.date()] = float(pred_val)

    for dt_idx in hist_dates:
        d = dt_idx.date()
        actual_val = float(series.loc[dt_idx])
        pred_val = test_pred_map.get(d, _weighted_moving_average(series.loc[:dt_idx].values, window=14))
        points.append(
            ForecastPoint(
                date=d,
                actual=round(actual_val, 2),
                predicted=round(max(0.0, pred_val), 2),
                lower_bound=round(max(0.0, pred_val - 1.64 * residual_std), 2),
                upper_bound=round(max(0.0, pred_val + 1.64 * residual_std), 2),
            )
        )

    # Iterative multi-step future forecast
    extended_vals = list(values)
    future_preds: List[float] = []
    base_trend_idx = float(len(series))

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        for step in range(1, compute_horizon + 1):
            f_date = today + timedelta(days=step)
            if use_rf:
                lag_1 = extended_vals[-1]
                lag_7 = extended_vals[-7] if len(extended_vals) >= 7 else extended_vals[0]
                rm7 = float(np.mean(extended_vals[-7:]))
                rm14 = float(np.mean(extended_vals[-14:]))
                rs7 = float(np.std(extended_vals[-7:]))
                dow = float(f_date.weekday())
                doy = float(f_date.timetuple().tm_yday)
                features = np.array(
                    [[
                        lag_1,
                        lag_7,
                        rm7,
                        rm14,
                        rs7,
                        dow,
                        math.sin(2.0 * np.pi * doy / 365.25),
                        math.cos(2.0 * np.pi * doy / 365.25),
                        base_trend_idx + step - 1,
                    ]],
                    dtype=float,
                )
                pred = float(max(0.0, rf_full.predict(features)[0]))
            else:
                pred = max(0.0, _weighted_moving_average(np.array(extended_vals), window=14))

            extended_vals.append(pred)
            future_preds.append(pred)
            spread = 1.64 * residual_std * math.sqrt(1.0 + step * 0.04)
            points.append(
                ForecastPoint(
                    date=f_date,
                    actual=None,
                    predicted=round(pred, 2),
                    lower_bound=round(max(0.0, pred - spread), 2),
                    upper_bound=round(pred + spread, 2),
                )
            )

    avg_daily = float(np.mean(future_preds)) if future_preds else 0.0
    total_demand = float(np.sum(future_preds))

    res = ForecastResponse(
        facility_id=facility_id,
        facility_name=fac_name,
        medicine_id=medicine_id,
        medicine_name=med_name,
        strength=strength,
        dosage_form=dosage_form,
        horizon_days=compute_horizon,
        model_used=model_label,
        is_baseline_estimate=False,
        data_points_count=n_points,
        average_daily_forecast=round(avg_daily, 2),
        total_forecast_demand=round(total_demand, 2),
        confidence_note=(
            f"Evaluated on chronological {len(test_df)}-day holdout "
            f"(MAE={selected_metrics['mae']}, Baseline MAE={baseline_metrics['mae']}). "
            "90% prediction bands derived from holdout residuals."
        ),
        metrics=selected_metrics,
        series=points,
    )
    intelligence_cache.set(base_key, res)
    return _slice_forecast(res, horizon_days)


def get_average_daily_consumption(
    db: Session,
    facility_id: int,
    medicine_id: int,
    ref_date: Optional[date] = None,
) -> Tuple[float, int]:
    """Compute exact ADC = Total consumption / Number of observation days."""
    series = _load_daily_consumption_series(db, facility_id, medicine_id, ref_date=ref_date)
    if len(series) == 0:
        return 0.0, 0
    return float(series.sum() / len(series)), len(series)
