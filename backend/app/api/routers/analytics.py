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
    InspectorRequest,
    InspectorResponse,
)
from app.core.concurrency import ConcurrencyGuards
from app.db.models import DatasetSession
from app.services.analytics_service import compute_dashboard, compute_inspector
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
