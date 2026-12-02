"""Environment-aware application settings for Phase 1 initialization."""

from dataclasses import dataclass
import os
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[2]


def _parse_origins(raw: str) -> list[str]:
    """Split comma-separated origin URLs, discarding blanks."""
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


@dataclass(frozen=True)
class Settings:
    """Minimal configuration settings for Phase 1 health and CORS setup."""

    app_name: str = "ProfitLens API"
    app_version: str = "0.1.0"
    environment: str = os.getenv("ENVIRONMENT", "development")
    deployment_profile: str = os.getenv("DEPLOYMENT_PROFILE", "LOCAL_DEV")
    cors_origins: tuple[str, ...] = tuple(
        _parse_origins(
            os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
        )
    )
    dataset_path: Path = (
        BACKEND_DIR / os.getenv("DATASET_PATH", "data/Sample - Superstore.csv")
    )


settings = Settings()
