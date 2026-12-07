from datetime import date, datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: "UserRead"


class LoginRequest(BaseModel):
    username: str = Field(min_length=2, max_length=64)
    password: str = Field(min_length=4, max_length=128)


class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=128)
    password: str = Field(min_length=8, max_length=128)
    role: str = Field(default="PHARMACIST")
    facility_id: Optional[int] = None

    @field_validator("role")
    @classmethod
    def validate_role(cls, v: str) -> str:
        allowed = {"ADMIN", "FACILITY_MANAGER", "PHARMACIST"}
        if v not in allowed:
            raise ValueError(f"Role must be one of {sorted(allowed)}")
        return v


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: str
    full_name: str
    role: str
    facility_id: Optional[int] = None
    is_active: bool


class FacilityRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    facility_type: str
    address: str
    city: str
    latitude: float
    longitude: float
    contact_name: str
    contact_phone: str
    contact_email: str
    cold_chain_capable: bool
    is_simulation_entity: bool = False


class FacilitySummaryRead(FacilityRead):
    total_units: int = 0
    distinct_medicines: int = 0
    expiring_batches_count: int = 0
    critical_alerts_count: int = 0


class MedicineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sku: str
    name: str
    generic_name: str
    strength: str
    dosage_form: str
    unit_of_measurement: str
    category: str
    storage_requirement: str
    unit_cost: float
    is_critical_essential: bool


class InventoryBatchRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    facility_id: int
    medicine_id: int
    batch_number: str
    available_quantity: int
    initial_quantity: int
    manufacturing_date: date
    expiry_date: date
    storage_requirement: str
    status: str
    days_until_expiry: Optional[int] = None


class InventoryItemSummary(BaseModel):
    id: str  # composite "{facility_id}-{medicine_id}" or primary batch id for updates
    facility_id: int
    facility_name: str
    facility_code: str
    medicine_id: int
    medicine_name: str
    generic_name: str
    strength: str
    dosage_form: str
    unit_of_measurement: str
    category: str
    storage_requirement: str
    total_available_quantity: int
    usable_quantity: int
    expired_quantity: int
    batch_count: int
    nearest_expiry_date: Optional[date] = None
    safety_stock: int
    lead_time_days: int


class InventoryCreateRequest(BaseModel):
    facility_id: int = Field(gt=0)
    medicine_id: int = Field(gt=0)
    batch_number: str = Field(min_length=2, max_length=64)
    quantity: int = Field(gt=0, le=1_000_000)
    manufacturing_date: date
    expiry_date: date
    storage_requirement: Optional[str] = None

    @field_validator("expiry_date")
    @classmethod
    def check_expiry_after_mfg(cls, v: date, info) -> date:
        mfg = info.data.get("manufacturing_date")
        if mfg and v <= mfg:
            raise ValueError("expiry_date must be after manufacturing_date")
        return v


class InventoryUpdateRequest(BaseModel):
    available_quantity: Optional[int] = Field(default=None, ge=0, le=1_000_000)
    status: Optional[str] = None
    expiry_date: Optional[date] = None
    notes: Optional[str] = Field(default=None, max_length=255)

    @field_validator("status")
    @classmethod
    def check_status(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in {"ACTIVE", "QUARANTINED", "EXPIRED", "DEPLETED"}:
            raise ValueError("Invalid batch status")
        return v


class ConsumeInventoryRequest(BaseModel):
    facility_id: int = Field(gt=0)
    medicine_id: int = Field(gt=0)
    quantity: int = Field(gt=0, le=100_000)
    consumption_date: Optional[date] = None
    notes: Optional[str] = Field(default=None, max_length=255)


class ConsumptionHistoryItem(BaseModel):
    id: int
    facility_id: int
    facility_name: str
    medicine_id: int
    medicine_name: str
    strength: str
    dosage_form: str
    batch_id: Optional[int] = None
    quantity_consumed: int
    consumption_date: date
    notes: Optional[str] = None


class ForecastPoint(BaseModel):
    date: date
    actual: Optional[float] = None
    predicted: float
    lower_bound: float
    upper_bound: float


class ForecastResponse(BaseModel):
    facility_id: int
    facility_name: str
    medicine_id: int
    medicine_name: str
    strength: str
    dosage_form: str
    horizon_days: int
    model_used: str
    is_baseline_estimate: bool
    data_points_count: int
    average_daily_forecast: float
    total_forecast_demand: float
    confidence_note: str
    metrics: Dict[str, Optional[float]]
    series: List[ForecastPoint]
    is_simulated_data: bool = True


class StockoutAlertRead(BaseModel):
    id: str
    facility_id: int
    facility_name: str
    medicine_id: int
    medicine_name: str
    strength: str
    dosage_form: str
    usable_stock: int
    pending_po_quantity: int
    confirmed_incoming_transfer: int
    average_daily_consumption: float
    forecast_daily_consumption: float
    days_of_stock: Optional[float] = None
    reorder_point: float
    safety_stock: int
    supplier_lead_time_days: int
    estimated_stockout_date: Optional[date] = None
    can_procurement_arrive_in_time: bool
    reorder_required: bool
    risk_level: str
    explanation: str


class ExpiryRiskRead(BaseModel):
    batch_id: int
    batch_number: str
    facility_id: int
    facility_name: str
    medicine_id: int
    medicine_name: str
    strength: str
    dosage_form: str
    available_quantity: int
    expiry_date: date
    days_until_expiry: int
    forecast_daily_consumption: float
    expected_consumption_before_expiry: float
    estimated_units_at_risk: int
    potential_wastage_value: float
    risk_level: str
    recommended_action: str
    explanation: str


class TransferItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    batch_id: int
    batch_number: str
    quantity: int
    expiry_date: date


class TransferProposalRead(BaseModel):
    id: int
    proposal_code: str
    source_facility_id: int
    source_facility_name: str
    destination_facility_id: int
    destination_facility_name: str
    medicine_id: int
    medicine_name: str
    strength: str
    dosage_form: str
    status: str
    recommended_quantity: int
    distance_km: float
    estimated_transport_hours: float
    estimated_delivery_date: date
    reason: str
    validation_summary: str
    optimization_score: float
    expected_source_stock_after: int
    expected_destination_stock_after: int
    items: List[TransferItemRead]
    created_at: datetime
    approved_at: Optional[datetime] = None


class ProcurementRecommendationRead(BaseModel):
    id: str
    facility_id: int
    facility_name: str
    medicine_id: int
    medicine_name: str
    strength: str
    dosage_form: str
    current_usable_stock: int
    pending_po_quantity: int
    confirmed_incoming_transfer: int
    forecasted_requirement: float
    safety_stock: int
    reorder_point: float
    recommended_quantity: int
    supplier_lead_time_days: int
    min_order_quantity: int
    suggested_procurement_date: date
    estimated_cost: float
    priority: str
    explanation: str


class InsightItemRead(BaseModel):
    recommendation_id: str
    category: str
    severity: str
    title: str
    affected_facilities: List[str]
    medicine_label: str
    summary: str
    calculations: Dict[str, Any]
    constraints_checked: List[str]
    rejected_alternatives: List[str]
    next_action: str


class DashboardInsightsResponse(BaseModel):
    total_facilities: int
    total_medicines: int
    total_batches: int
    critical_stockout_alerts: int
    high_risk_medicines: int
    expiry_risk_batches: int
    pending_transfer_proposals: int
    procurement_recommendations_count: int
    network_health_score: float
    risk_breakdown: Dict[str, int]
    recent_alerts: List[StockoutAlertRead]
    top_insights: List[InsightItemRead]
    is_simulated_data: bool = True


class SimulationResultResponse(BaseModel):
    scenario_name: str
    medicine_name: str
    supplier_lead_time_days: int
    before_state: List[Dict[str, Any]]
    proposed_transfer: Optional[TransferProposalRead] = None
    after_transfer_state: List[Dict[str, Any]]
    procurement_after_transfer: Optional[ProcurementRecommendationRead] = None
    explanation: str
