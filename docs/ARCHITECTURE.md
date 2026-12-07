# MediBridge AI — Architecture Overview

## System Architecture
MediBridge AI uses a modular, single-deployment REST architecture:
- **Frontend**: React 18 + Vite + Tailwind CSS + Recharts + Lucide React, organized into pages, layouts, reusable accessible components, auth context, and a centralized API client (`src/services/api.js`).
- **Backend**: Python FastAPI + Pydantic v2 + SQLAlchemy 2.0, separated into API routers (`app/api/`), core security/config/caching (`app/core/`), ORM models (`app/models/`), schemas (`app/schemas/`), database session & deterministic seed (`app/database/`), and domain intelligence services (`app/services/`).
- **Database**: Normalized 11-table relational schema supporting both PostgreSQL and SQLite (with WAL mode & `PRAGMA foreign_keys=ON`).

## Core Intelligence Engines
1. **Inventory & FEFO (`inventory_service.py`)**: Tracks distinct `(name, strength, dosage_form)` SKUs at batch level, enforces cold-chain compatibility, and deducts consumption strictly by earliest non-expired expiry date (FEFO).
2. **Demand Forecasting (`forecasting.py`)**: Builds contiguous daily consumption series with calendar, lag, rolling, and sinusoidal seasonality features. Evaluates a Weighted Moving Average (WMA) baseline against Scikit-learn `RandomForestRegressor` using chronological holdout validation (never random splitting).
3. **Stockout Intelligence (`stockout.py`)**: Computes ADC, Days of Stock (DOS), Reorder Point (`ROP = forecast_daily * lead_time + safety_stock`), estimated stockout date, procurement arrival feasibility, and configurable risk thresholds.
4. **Expiry Intelligence (`expiry.py`)**: Simulates exact FEFO batch consumption timelines across all batches of a medicine at each facility to compute units at risk and potential wastage value before expiry.
5. **Redistribution Optimizer (`redistribution.py`)**: Uses SciPy HiGHS Mixed-Integer Linear Programming (`scipy.optimize.milp`) with greedy fallback, validating 10 constraints (medicine/strength match, donor stock, donor safety stock + lead-time buffer, recipient shortage, stockout date, batch expiry + transit buffer, transport hours, distance, cold-chain compatibility, and active transfer deduplication).
6. **Procurement Planning (`procurement.py`)**: Computes net order quantities (`Target Requirement - Available Projected Supply`) subtracting confirmed incoming transfers and pending purchase orders to avoid duplicate ordering.
7. **AI Decision Intelligence (`explanations.py`)**: Deterministic, calculation-grounded explanation engine that turns live engine outputs into structured human-readable audit explanations without hallucinated numbers.
