"""Strict Pydantic v2 schemas for FilterState, dashboard, inspector, and exports."""

from datetime import date
from typing import Any, Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictAnalyticsSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FilterState(StrictAnalyticsSchema):
    """Unified FilterState shared across dashboard, inspector, and exports."""

    date_from: date | None = None
    date_to: date | None = None
    regions: list[str] = Field(default_factory=list)
    states: list[str] = Field(default_factory=list)
    categories: list[str] = Field(default_factory=list)
    sub_categories: list[str] = Field(default_factory=list)
    segments: list[str] = Field(default_factory=list)
    ship_modes: list[str] = Field(default_factory=list)
    discount_min: float = Field(default=0.0, ge=0.0, le=1.0)
    discount_max: float = Field(default=1.0, ge=0.0, le=1.0)
    profit_sign: Literal["all", "profitable", "break_even", "loss_making"] = "all"
    duplicate_mode: Literal["include", "exclude"] = "include"

    @model_validator(mode="after")
    def _validate_bounds(self) -> "FilterState":
        if (
            self.date_from is not None
            and self.date_to is not None
            and self.date_from > self.date_to
        ):
            raise ValueError("date_from must be less than or equal to date_to.")
        if self.discount_min > self.discount_max:
            raise ValueError("discount_min must be less than or equal to discount_max.")
        return self


class DashboardRequest(StrictAnalyticsSchema):
    filters: FilterState = Field(default_factory=FilterState)
    trend_granularity: Literal["monthly", "yearly"] = "monthly"


class ExportRequest(StrictAnalyticsSchema):
    filters: FilterState = Field(default_factory=FilterState)
    trend_granularity: Literal["monthly", "yearly"] = "monthly"


class InspectorRequest(StrictAnalyticsSchema):
    view: Literal["loss_lines", "net_loss_orders", "product_groups"] = "loss_lines"
    search: str = Field(default="", max_length=120)
    sort_by: str | None = Field(default=None, max_length=64)
    sort_dir: Literal["asc", "desc"] = "asc"
    page: int = Field(default=1, ge=1, le=10_000)
    page_size: Literal[25, 50, 100] = 50
    filters: FilterState = Field(default_factory=FilterState)


class MatrixRequest(StrictAnalyticsSchema):
    filters: FilterState = Field(default_factory=FilterState)
    sales_threshold: float | None = Field(default=None, ge=0.0)
    margin_threshold_pct: float = Field(default=0.0, ge=-1000.0, le=1000.0)
    limit: int = Field(default=250, ge=10, le=250)


class InsightsRequest(StrictAnalyticsSchema):
    filters: FilterState = Field(default_factory=FilterState)


class KpiSummaryOut(BaseModel):
    total_sales: float
    total_order_line_profit: float
    profit_margin_pct: float | None = None
    total_loss_amount: float
    unique_orders: int
    units_sold: int
    aov: float | None = None
    simple_mean_discount_pct: float | None = None
    break_even_lines: int
    loss_making_lines: int
    loss_making_line_rate_pct: float | None = None
    orders_with_any_loss_line: int
    orders_with_any_loss_rate_pct: float | None = None
    net_loss_making_orders: int
    net_loss_making_order_rate_pct: float | None = None


class TrendPointOut(BaseModel):
    period: str
    sales: float
    profit: float
    profit_margin_pct: float | None = None
    orders: int
    line_count: int


class DiscountTierOut(BaseModel):
    tier_label: str
    discount_min: float
    discount_max: float
    sales: float
    profit: float
    profit_margin_pct: float | None = None
    loss_line_count: int
    line_count: int
    loss_line_rate_pct: float | None = None


class DisclaimersOut(BaseModel):
    profit_scope: str
    discount_causality: str


class DashboardResponse(BaseModel):
    dataset_id: uuid.UUID
    filter_echo: dict[str, Any]
    row_count: int
    contains_non_positive_rows: bool
    kpis: KpiSummaryOut
    trends: list[TrendPointOut]
    by_category: list[dict[str, Any]]
    by_sub_category: list[dict[str, Any]]
    by_region: list[dict[str, Any]]
    by_state: list[dict[str, Any]]
    by_segment: list[dict[str, Any]]
    by_ship_mode: list[dict[str, Any]]
    by_discount_tier: list[DiscountTierOut]
    by_product: list[dict[str, Any]]
    disclaimers: DisclaimersOut


class InspectorResponse(BaseModel):
    view: str
    page: int
    page_size: int
    total_items: int
    total_pages: int
    items: list[dict[str, Any]]


class MatrixResponse(BaseModel):
    dataset_id: uuid.UUID
    row_count: int
    total_product_groups: int
    returned_points: int
    total_sales: float = 0.0
    total_profit: float = 0.0
    thresholds: dict[str, Any]
    quadrant_counts: dict[str, int]
    quadrant_totals: dict[str, dict[str, Any]]
    points: list[dict[str, Any]]
    matrix_2d: list[dict[str, Any]]
    disclaimers: DisclaimersOut


class ObservationFindingOut(BaseModel):
    id: str
    kind: Literal["loss_diagnosis", "driver_insight", "anomaly"]
    severity: Literal["critical", "warning", "info"]
    title: str
    observation: str
    threshold_applied: str
    limitation: str
    metrics: dict[str, Any]


class AnomalyDetectorSummaryOut(BaseModel):
    detector_id: str
    label: str
    unit: str
    status: str
    method: str
    sample_count: int
    flagged_count: int
    flagged_rate_pct: float
    median: float | None = None
    mad: float | None = None
    q1: float | None = None
    q3: float | None = None
    iqr: float | None = None
    lower_bound: float | None = None
    upper_bound: float | None = None
    threshold_description: str
    examples: list[dict[str, Any]] = Field(default_factory=list)


class DiagnosticDisclaimersOut(DisclaimersOut):
    diagnostic_scope: str
    anomaly_policy: str


class InsightsResponse(BaseModel):
    dataset_id: uuid.UUID
    filter_echo: dict[str, Any]
    row_count: int
    contains_non_positive_rows: bool
    kpis: KpiSummaryOut
    summary_counts: dict[str, int]
    findings: list[ObservationFindingOut]
    anomaly_detectors: list[AnomalyDetectorSummaryOut]
    disclaimers: DiagnosticDisclaimersOut
