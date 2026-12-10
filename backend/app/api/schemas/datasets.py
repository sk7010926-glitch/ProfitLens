"""Pydantic v2 schemas for Phase 5 dataset loading, validation summary, and sessions."""

from datetime import datetime
from typing import Any
import uuid

from pydantic import BaseModel, Field

from app.api.schemas.auth import QuotaSummaryOut


class ValidationWarningOut(BaseModel):
    code: str
    severity: str
    message: str


class FilterBoundsOut(BaseModel):
    date_min: str | None = None
    date_max: str | None = None
    discount_min: float | None = None
    discount_max: float | None = None
    regions: list[str]
    states: list[str]
    categories: list[str]
    sub_categories: list[str]
    segments: list[str]
    ship_modes: list[str]


class DatasetValidationSummaryOut(BaseModel):
    postal_codes_needing_padding: int
    whitespace_cells_with_edge_spaces: int
    non_breaking_spaces_detected: int
    missing_text_cells_total: int
    missing_text_by_column: dict[str, int]
    missing_ship_date_rows: int
    row_id_warnings: int
    exact_business_duplicate_pairs: int
    exact_business_duplicate_extra_rows: int
    split_order_product_pairs: int
    product_id_multi_name_count: int
    product_name_multi_id_count: int
    customer_id_multi_name_count: int
    postal_codes_shared_across_cities: int
    non_positive_sales_rows: int
    non_positive_qty_rows: int
    non_positive_sales_or_qty_rows: int
    ship_before_order_rows: int


class DatasetDetailResponse(BaseModel):
    dataset_id: uuid.UUID
    source_type: str
    display_name: str
    validation_status: str
    encoding_used: str
    parse_time_ms: int
    peak_rss_mb: float
    row_count: int
    compressed_size_bytes: int
    error_report_id: uuid.UUID | None = None
    validation_summary: DatasetValidationSummaryOut
    cleaning_summary: dict[str, Any] | None = None
    warnings: list[ValidationWarningOut]
    filter_bounds: FilterBoundsOut
    data_health: dict[str, Any] | None = None
    lineage: list[dict[str, Any]] = Field(default_factory=list)
    created_at: datetime | str
    expires_at: datetime | str


class ValidationErrorItemOut(BaseModel):
    error_index: int
    csv_row_number: int
    excel_row_number: int | None = None
    column_name: str
    invalid_value: str
    error_code: str
    error_type: str
    description: str
    suggested_correction: str


class ErrorReportQuotaOut(BaseModel):
    active_reports: int
    max_reports: int
    storage_used_bytes: int


class ErrorReportListItemOut(BaseModel):
    report_id: uuid.UUID
    dataset_id: uuid.UUID | None = None
    source_type: str
    display_name: str
    validation_status: str
    validation_incomplete: bool
    incomplete_reason: str | None = None
    total_errors: int
    affected_rows: int
    compressed_size_bytes: int
    created_at: datetime
    expires_at: datetime


class ErrorReportListResponse(BaseModel):
    reports: list[ErrorReportListItemOut]
    quota: ErrorReportQuotaOut


class PaginatedErrorReportResponse(BaseModel):
    report_id: uuid.UUID
    dataset_id: uuid.UUID | None = None
    source_type: str
    display_name: str
    validation_status: str
    validation_incomplete: bool
    incomplete_reason: str | None = None
    total_errors: int
    affected_rows: int
    errors_by_column: dict[str, int]
    errors_by_type: dict[str, int]
    compressed_size_bytes: int
    page: int
    page_size: int
    filtered_total_errors: int
    total_pages: int
    created_at: datetime | str
    expires_at: datetime | str
    items: list[ValidationErrorItemOut]


class ErrorReportDeleteResponse(BaseModel):
    report_id: uuid.UUID
    status: str
    message: str


class DatasetListItemOut(BaseModel):
    dataset_id: uuid.UUID
    source_type: str
    display_name: str
    encoding_used: str
    row_count: int
    compressed_size_bytes: int
    created_at: datetime
    last_accessed_at: datetime
    expires_at: datetime


class DatasetListResponse(BaseModel):
    datasets: list[DatasetListItemOut]
    quota: QuotaSummaryOut


class DatasetDeleteResponse(BaseModel):
    dataset_id: uuid.UUID
    status: str
    message: str


class InspectColumnsResponse(BaseModel):
    file_format: str
    encoding_used: str
    sheets: list[str] = Field(default_factory=list)
    selected_sheet: str | None = None
    source_columns: list[str]
    required_columns: list[str]
    suggested_mapping: dict[str, str | None]
    confidence: dict[str, float]
    ambiguous_fields: list[str] = Field(default_factory=list)
    missing_required_columns: list[str] = Field(default_factory=list)
    formula_errors_detected: list[dict[str, Any]] = Field(default_factory=list)
    requires_confirmation: bool
    sample_rows: list[dict[str, str]] = Field(default_factory=list)
