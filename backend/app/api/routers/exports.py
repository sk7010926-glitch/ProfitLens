"""Filtered CSV, JSON summary, and full cleaned CSV export routes (Phase 6)."""

from fastapi import APIRouter, Depends, Response
from fastapi.responses import StreamingResponse

from app.api.dependencies import (
    get_blob_store_dep,
    get_concurrency_guards,
    get_session_store,
    require_owned_dataset,
)
from app.api.schemas.analytics import ExportRequest
from app.core.concurrency import ConcurrencyGuards
from app.db.models import DatasetSession
from app.services.blob_store import DatasetBlobStore
from app.services.export_service import (
    build_filtered_json_summary,
    stream_cleaned_dataset_csv,
    stream_filtered_csv,
)
from app.services.session_store import SessionStore

router = APIRouter(prefix="/api/datasets", tags=["exports"])


@router.post("/{dataset_id}/export/csv")
def export_filtered_csv(
    payload: ExportRequest,
    dataset: DatasetSession = Depends(require_owned_dataset),
    session_store: SessionStore = Depends(get_session_store),
    concurrency: ConcurrencyGuards = Depends(get_concurrency_guards),
) -> StreamingResponse:
    """Stream formula-safe filtered CSV attachment aligned with dashboard filters."""
    stream = stream_filtered_csv(
        dataset=dataset,
        filters=payload.filters,
        session_store=session_store,
        concurrency=concurrency,
    )
    return StreamingResponse(
        stream,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="profitlens_filtered_{dataset.dataset_id}.csv"',
            "Cache-Control": "no-store",
        },
    )


@router.post("/{dataset_id}/export/json")
def export_filtered_json(
    payload: ExportRequest,
    dataset: DatasetSession = Depends(require_owned_dataset),
    session_store: SessionStore = Depends(get_session_store),
    concurrency: ConcurrencyGuards = Depends(get_concurrency_guards),
    blob_store: DatasetBlobStore = Depends(get_blob_store_dep),
) -> Response:
    """Download filtered JSON analytics summary aligned with /dashboard."""
    raw_json = build_filtered_json_summary(
        dataset=dataset,
        filters=payload.filters,
        trend_granularity=payload.trend_granularity,
        session_store=session_store,
        concurrency=concurrency,
        blob_store=blob_store,
    )
    return Response(
        content=raw_json,
        media_type="application/json; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="profitlens_summary_{dataset.dataset_id}.json"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/{dataset_id}/export/cleaned-csv")
def export_cleaned_csv(
    dataset: DatasetSession = Depends(require_owned_dataset),
    blob_store: DatasetBlobStore = Depends(get_blob_store_dep),
) -> StreamingResponse:
    """Stream full unfiltered cleaned CSV preserving 5-digit string ZIP codes."""
    stream = stream_cleaned_dataset_csv(dataset=dataset, blob_store=blob_store)
    return StreamingResponse(
        stream,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="profitlens_cleaned_{dataset.dataset_id}.csv"',
            "Cache-Control": "no-store",
        },
    )
