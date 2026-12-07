# MediBridge AI
### AI-Powered Healthcare Medicine Supply Intelligence & Redistribution Platform

**MediBridge AI** prevents medicine shortages before stock hits zero by combining batch-level FEFO inventory management, machine-learning demand forecasting, predictive stockout detection, expiry wastage intelligence, constrained donor-recipient redistribution optimization, net procurement planning, and calculation-grounded explainable AI insights.

> **Simulation Notice:** All facility records, medicine batches, consumption histories, suppliers, and transportation metrics in the default dataset are deterministically simulated (`SIMULATION_SEED=42`). No real hospital integration or physical transfer is performed.

---

## Key Capabilities

- **Multi-Facility Inventory (FEFO):** Batch-level tracking separating distinct strengths and dosage forms, cold-chain validation, and strict First-Expiry-First-Out consumption.
- **AI Demand Forecasting:** Weighted Moving Average baseline + Scikit-learn Random Forest Regressor evaluated with strict chronological holdout validation (7, 14, and 30-day horizons).
- **Predictive Stockout Intelligence:** Computes Average Daily Consumption (ADC), Days of Stock (DOS), Reorder Point (ROP), estimated stockout date, and supplier lead-time feasibility.
- **Expiry Intelligence:** FEFO-sequenced batch consumption timeline projecting units at risk and wastage value prior to expiry.
- **Smart Resource Redistribution Engine:** Constrained MILP optimization (`scipy.optimize.milp` HiGHS solver) matching surplus donor facilities with at-risk recipients while enforcing safety stock, batch expiry, cold-chain capability, transport duration, and human-in-the-loop approval.
- **Intelligent Procurement Planning:** Computes net purchase quantities subtracting usable stock, pending POs, and confirmed incoming transfers.
- **AI Decision Intelligence:** Deterministic, calculation-grounded explanations for every alert, transfer proposal, and procurement action.
- **Interactive Medicine X Simulation:** Executable 3-facility scenario (`Facility A: 5u @ 3u/day`, `Facility B: 100u`, `Facility C: 20u`, 6-day lead time) demonstrating live detection, 13-unit redistribution (`Facility A: 5 -> 18`, 1.67 -> 6.0 days coverage), and follow-up procurement planning.

---

## Project Structure

```
MEDIBRIDGE AI/
├── backend/
│   ├── app/
│   │   ├── api/            # FastAPI routers & RBAC dependencies
│   │   ├── core/           # Settings, Argon2/JWT security, TTL cache
│   │   ├── database/       # SQLAlchemy session & deterministic seed
│   │   ├── models/         # 11 relational domain tables
│   │   ├── schemas/        # Pydantic v2 request/response models
│   │   ├── services/       # Forecasting, Stockout, Expiry, Redistribution, Procurement, Explanations, Simulation
│   │   └── main.py         # Application factory & startup lifecycle
│   ├── tests/              # Pytest + FastAPI TestClient suite
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/     # RiskBadge, StatCard, FacilityMap, AccessibleChartWrapper, Modal
│   │   ├── hooks/          # AuthContext & RBAC helpers
│   │   ├── layouts/        # Accessible responsive DashboardLayout
│   │   ├── pages/          # 9 pages (Login, Executive Dashboard, Inventory, Forecasting, Stockout, Expiry, Redistribution, Procurement, AI Insights)
│   │   ├── services/       # API client
│   │   └── utils/          # Formatting helpers
│   ├── tests/              # Vitest + React Testing Library suite
│   └── package.json
├── data/
├── docs/
├── .env.example
└── README.md
```

---

## Local Setup & Installation

### 1. Environment Configuration
Copy `.env.example` to `.env` if you wish to override defaults:
```bash
cp .env.example .env
```
By default, MediBridge AI uses SQLite (`sqlite:///./medibridge.db`) with foreign-key enforcement and WAL mode enabled. To use PostgreSQL instead, set `DATABASE_URL` in `.env` (for example: `postgresql+psycopg2://medibridge:password@localhost:5432/medibridge`) and install `psycopg2-binary`.

### 2. Backend Setup
```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
```

### 3. Frontend Setup
```bash
cd frontend
npm install
```

---

## Running the Application

### Start Backend API (`http://localhost:8000`)
The database schema (`init_db`) and deterministic 12-facility / 24-medicine / 100-day simulated dataset (`seed_database`) initialize automatically on first startup.
```bash
cd backend
.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 0.0.0.0 --port 8000
```
Interactive API documentation is available at `http://localhost:8000/docs`.

### Start Frontend UI (`http://localhost:5173`)
```bash
cd frontend
npm run dev
```
Open `http://localhost:5173` in your browser. Vite proxies `/api/*` requests directly to `http://localhost:8000`.

---

## Local Development Demo Credentials

| Role | Username | Password | Permissions |
| :--- | :--- | :--- | :--- |
| **ADMIN** | `admin` | `Admin@MediBridge2026` | Full network access across all 12 facilities, transfer generation & approvals |
| **FACILITY_MANAGER** | `manager1` | `Manager@MediBridge2026` | Manage Facility 1 inventory & approve/reject transfers involving Facility 1 |
| **FACILITY_MANAGER** | `manager2` | `Manager@MediBridge2026` | Manage Facility 3 inventory & approve/reject transfers involving Facility 3 |
| **PHARMACIST** | `pharmacist1` | `Pharma@MediBridge2026` | View network intelligence & record FEFO consumption at Facility 2 (cannot approve transfers) |

---

## Running Automated Tests

### Backend Tests (Pytest)
```bash
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

### Frontend Tests & Production Build (Vitest + Vite)
```bash
cd frontend
npm test
npm run build
```
