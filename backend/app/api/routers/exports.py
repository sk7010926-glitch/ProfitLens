"""Safe CSV/JSON report export router module (reserved for Phase 5 implementation)."""

from fastapi import APIRouter

router = APIRouter(prefix="/api/datasets", tags=["exports"])
