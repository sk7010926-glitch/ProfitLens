"""Environment-aware application settings for ProfitLens backend."""

from dataclasses import dataclass
import os
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_DATABASE_URL = (
    "postgresql+psycopg://postgres:CHANGE_ME@127.0.0.1:5432/profitlens"
)


def _load_dotenv(env_path: Path) -> None:
    """Load key=value pairs from backend/.env without overriding process env vars."""
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key:
            os.environ.setdefault(key, value)


_load_dotenv(BACKEND_DIR / ".env")


def _parse_origins(raw: str) -> list[str]:
    """Split comma-separated origin URLs, discarding blanks."""
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


def get_database_url() -> str:
    """Return active PostgreSQL SQLAlchemy runtime connection URL from environment."""
    return os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL)


def get_migration_database_url() -> str:
    """Return PostgreSQL URL for Alembic migrations, defaulting to DATABASE_URL."""
    return os.getenv("MIGRATION_DATABASE_URL") or get_database_url()


@dataclass(frozen=True)
class Settings:
    """Application runtime configuration loaded from environment and backend/.env."""

    app_name: str = "ProfitLens API"
    app_version: str = "0.1.0"
    environment: str = os.getenv("ENVIRONMENT", "development")
    deployment_profile: str = os.getenv("DEPLOYMENT_PROFILE", "LOCAL_DEV")
    database_url: str = get_database_url()
    storage_backend: str = os.getenv("STORAGE_BACKEND", "local")
    local_storage_dir: Path = BACKEND_DIR / os.getenv("LOCAL_STORAGE_DIR", "tmp")
    cors_origins: tuple[str, ...] = tuple(
        _parse_origins(
            os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
        )
    )
    dataset_path: Path = (
        BACKEND_DIR / os.getenv("DATASET_PATH", "data/Sample - Superstore.csv")
    )


settings = Settings()
