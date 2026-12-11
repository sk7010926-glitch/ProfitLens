"""Dashboard snapshot and paginated loss/product inspector routes (Phase 6)."""

from fastapi import APIRouter, Depends

from app.api.dependencies import (
    get_concurrency_guards,
    get_session_store,
    require_owned_dataset,
)
from app.api.schemas.analytics import (
    DashboardRequest,
    DashboardResponse,
    InsightsRequest,
    InsightsResponse,
    InspectorRequest,
    InspectorResponse,
    MatrixRequest,
    MatrixResponse,
)
from app.core.concurrency import ConcurrencyGuards
from app.db.models import DatasetSession
from app.extensions.insight_engine import compute_diagnostic_insights
from app.services.analytics_service import (
    compute_dashboard,
    compute_inspector,
    compute_profitability_matrix,
)
from app.services.session_store import SessionStore

router = APIRouter(prefix="/api/datasets", tags=["analytics"])


@router.post("/{dataset_id}/dashboard", response_model=DashboardResponse)
def get_dashboard(
    payload: DashboardRequest,
    dataset: DatasetSession = Depends(require_owned_dataset),
    session_store: SessionStore = Depends(get_session_store),
    concurrency: ConcurrencyGuards = Depends(get_concurrency_guards),
) -> DashboardResponse:
    """Compute synchronized KPIs, trends, and dimensional breakdowns for active filters."""
    with concurrency.acquire("analytics"):
        with session_store.pin_dataset(
            dataset_id=dataset.dataset_id, blob_key=dataset.blob_key
        ) as df:
            result = compute_dashboard(
                df,
                dataset_id=dataset.dataset_id,
                filters=payload.filters,
                trend_granularity=payload.trend_granularity,
            )
    return DashboardResponse(**result)


@router.post("/{dataset_id}/inspector", response_model=InspectorResponse)
def get_inspector(
    payload: InspectorRequest,
    dataset: DatasetSession = Depends(require_owned_dataset),
    session_store: SessionStore = Depends(get_session_store),
    concurrency: ConcurrencyGuards = Depends(get_concurrency_guards),
) -> InspectorResponse:
    """Return server-paginated, search-filtered, allowlist-sorted inspector rows."""
    with concurrency.acquire("analytics"):
        with session_store.pin_dataset(
            dataset_id=dataset.dataset_id, blob_key=dataset.blob_key
        ) as df:
            result = compute_inspector(df, req=payload)
    return InspectorResponse(**result)


@router.post("/{dataset_id}/matrix", response_model=MatrixResponse)
def get_profitability_matrix(
    payload: MatrixRequest,
    dataset: DatasetSession = Depends(require_owned_dataset),
    session_store: SessionStore = Depends(get_session_store),
    concurrency: ConcurrencyGuards = Depends(get_concurrency_guards),
) -> MatrixResponse:
    """Compute Sales x Margin profitability quadrant matrix and 2D breakdowns (NF-12)."""
    with concurrency.acquire("analytics"):
        with session_store.pin_dataset(
            dataset_id=dataset.dataset_id, blob_key=dataset.blob_key
        ) as df:
            result = compute_profitability_matrix(
                df, dataset_id=dataset.dataset_id, req=payload
            )
    return MatrixResponse(**result)


@router.post("/{dataset_id}/insights", response_model=InsightsResponse)
def get_diagnostic_insights(
    payload: InsightsRequest,
    dataset: DatasetSession = Depends(require_owned_dataset),
    session_store: SessionStore = Depends(get_session_store),
    concurrency: ConcurrencyGuards = Depends(get_concurrency_guards),
) -> InsightsResponse:
    """Compute V2-A Profit Doctor, Automated Business Insights, and MAD/IQR Anomalies."""
    with concurrency.acquire("analytics"):
        with session_store.pin_dataset(
            dataset_id=dataset.dataset_id, blob_key=dataset.blob_key
        ) as df:
            result = compute_diagnostic_insights(
                df, dataset_id=dataset.dataset_id, filters=payload.filters
            )
    return InsightsResponse(**result)
