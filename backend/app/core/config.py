"""Environment-profiled application settings and startup security validation."""

from dataclasses import dataclass
import os
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_DATABASE_URL = (
    "postgresql+psycopg://postgres:CHANGE_ME@127.0.0.1:5432/profitlens"
)
VALID_ENVIRONMENTS = frozenset({"development", "staging", "test", "production"})
VALID_PROFILES = frozenset({"LOCAL_DEV", "CLOUD_512MB_DEMO", "CLOUD_2GB_PROD"})
VALID_STORAGE_BACKENDS = frozenset({"local", "ephemeral", "r2"})
VALID_EMAIL_BACKENDS = frozenset({"console", "brevo", "resend"})
PLACEHOLDER_SECRETS = frozenset(
    {"", "CHANGE_ME", "CHANGE_ME_PROXY_SECRET", "LOCAL_DEV_PROXY_SECRET"}
)


@dataclass(frozen=True)
class ResourceProfile:
    """Memory, concurrency, and quota limits per deployment tier."""

    max_upload_size_mb: int
    chunksize: int
    max_rows: int
    max_single_df_memory_mb: int
    max_cache_memory_mb: int
    max_memory_datasets: int
    max_concurrent_ingestions: int
    max_concurrent_auth_hashes: int
    argon2_memory_cost_kib: int
    max_concurrent_analytics: int
    max_user_datasets: int
    max_user_storage_mb: int
    max_global_storage_mb: int


PROFILE_DEFAULTS: dict[str, ResourceProfile] = {
    "LOCAL_DEV": ResourceProfile(
        max_upload_size_mb=25,
        chunksize=25_000,
        max_rows=150_000,
        max_single_df_memory_mb=300,
        max_cache_memory_mb=512,
        max_memory_datasets=2,
        max_concurrent_ingestions=1,
        max_concurrent_auth_hashes=2,
        argon2_memory_cost_kib=65_536,
        max_concurrent_analytics=4,
        max_user_datasets=3,
        max_user_storage_mb=50,
        max_global_storage_mb=5_000,
    ),
    "CLOUD_2GB_PROD": ResourceProfile(
        max_upload_size_mb=25,
        chunksize=25_000,
        max_rows=150_000,
        max_single_df_memory_mb=300,
        max_cache_memory_mb=512,
        max_memory_datasets=2,
        max_concurrent_auth_hashes=2,
        max_concurrent_ingestions=1,
        argon2_memory_cost_kib=65_536,
        max_concurrent_analytics=4,
        max_user_datasets=3,
        max_user_storage_mb=50,
        max_global_storage_mb=5_000,
    ),
    "CLOUD_512MB_DEMO": ResourceProfile(
        max_upload_size_mb=5,
        chunksize=10_000,
        max_rows=150_000,
        max_single_df_memory_mb=80,
        max_cache_memory_mb=80,
        max_memory_datasets=1,
        max_concurrent_ingestions=1,
        max_concurrent_auth_hashes=1,
        argon2_memory_cost_kib=19_456,
        max_concurrent_analytics=2,
        max_user_datasets=3,
        max_user_storage_mb=25,
        max_global_storage_mb=5_000,
    ),
}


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


def _parse_bool(raw: str | None, default: bool) -> bool:
    """Parse boolean environment string safely."""
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _parse_int(raw: str | None, default: int) -> int:
    """Parse positive integer environment override with fallback."""
    if raw is None or not raw.strip():
        return default
    return int(raw.strip())


def _parse_origins(raw: str) -> list[str]:
    """Split comma-separated origin URLs, discarding blanks."""
    return [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]


def get_database_url() -> str:
    """Return active PostgreSQL SQLAlchemy runtime connection URL from environment."""
    return os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL)


def get_migration_database_url() -> str:
    """Return PostgreSQL URL for Alembic migrations, defaulting to DATABASE_URL."""
    return os.getenv("MIGRATION_DATABASE_URL") or get_database_url()


@dataclass(frozen=True)
class Settings:
    """Validated ProfitLens backend settings supporting local Windows and cloud PaaS."""

    app_name: str = "ProfitLens API"
    app_version: str = "0.1.0"
    environment: str = "development"
    deployment_profile: str = "LOCAL_DEV"
    database_url: str = DEFAULT_DATABASE_URL
    migration_database_url: str = DEFAULT_DATABASE_URL
    storage_backend: str = "local"
    local_storage_dir: Path = BACKEND_DIR / "tmp"
    log_dir: Path = BACKEND_DIR / "logs"
    email_backend: str = "console"
    cors_origins: tuple[str, ...] = ("http://localhost:5173", "http://127.0.0.1:5173")
    cookie_secure: bool = False
    require_proxy_secret: bool = False
    trusted_proxy_secret: str = ""
    dataset_path: Path = BACKEND_DIR / "data/Sample - Superstore.csv"
    auth_idle_ttl_minutes: int = 120
    auth_absolute_ttl_hours: int = 24
    tmp_ttl_minutes: int = 120
    error_report_ttl_minutes: int = 60
    max_user_error_reports: int = 10
    max_validation_errors: int = 100_000
    max_daily_emails: int = 250
    r2_endpoint_url: str = ""
    r2_bucket_name: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    max_upload_size_mb: int = 25
    chunksize: int = 25_000
    max_rows: int = 150_000
    max_single_df_memory_mb: int = 300
    max_cache_memory_mb: int = 512
    max_memory_datasets: int = 2
    max_concurrent_ingestions: int = 1
    max_concurrent_auth_hashes: int = 2
    argon2_memory_cost_kib: int = 65_536
    max_concurrent_analytics: int = 4
    max_user_datasets: int = 3
    max_user_storage_mb: int = 50
    max_global_storage_mb: int = 5_000


def load_settings() -> Settings:
    """Construct Settings snapshot from current environment variables."""
    environment = os.getenv("ENVIRONMENT", "development").strip().lower()
    deployment_profile = os.getenv("DEPLOYMENT_PROFILE", "LOCAL_DEV").strip().upper()
    profile = PROFILE_DEFAULTS.get(deployment_profile, PROFILE_DEFAULTS["LOCAL_DEV"])
    email_backend = os.getenv("EMAIL_BACKEND", "console").strip().lower()
    default_daily_emails = 80 if email_backend == "resend" else 250

    raw_storage_dir = os.getenv("LOCAL_STORAGE_DIR", "tmp")
    raw_log_dir = os.getenv("LOG_DIR", "logs")
    raw_dataset_path = os.getenv("DATASET_PATH", "data/Sample - Superstore.csv")

    storage_path = Path(raw_storage_dir)
    if not storage_path.is_absolute():
        storage_path = BACKEND_DIR / storage_path

    log_path = Path(raw_log_dir)
    if not log_path.is_absolute():
        log_path = BACKEND_DIR / log_path

    dataset_path = Path(raw_dataset_path)
    if not dataset_path.is_absolute():
        dataset_path = BACKEND_DIR / dataset_path

    return Settings(
        environment=environment,
        deployment_profile=deployment_profile,
        database_url=get_database_url(),
        migration_database_url=get_migration_database_url(),
        storage_backend=os.getenv("STORAGE_BACKEND", "local").strip().lower(),
        local_storage_dir=storage_path,
        log_dir=log_path,
        email_backend=email_backend,
        cors_origins=tuple(
            _parse_origins(
                os.getenv(
                    "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
                )
            )
        ),
        cookie_secure=_parse_bool(os.getenv("COOKIE_SECURE"), False),
        require_proxy_secret=_parse_bool(os.getenv("REQUIRE_PROXY_SECRET"), False),
        trusted_proxy_secret=os.getenv("TRUSTED_PROXY_SECRET", ""),
        dataset_path=dataset_path,
        auth_idle_ttl_minutes=_parse_int(os.getenv("AUTH_IDLE_TTL_MINUTES"), 120),
        auth_absolute_ttl_hours=_parse_int(os.getenv("AUTH_ABSOLUTE_TTL_HOURS"), 24),
        tmp_ttl_minutes=_parse_int(os.getenv("TMP_TTL_MINUTES"), 120),
        error_report_ttl_minutes=_parse_int(
            os.getenv("ERROR_REPORT_TTL_MINUTES"), 60
        ),
        max_user_error_reports=_parse_int(
            os.getenv("MAX_USER_ERROR_REPORTS"), 10
        ),
        max_validation_errors=_parse_int(
            os.getenv("MAX_VALIDATION_ERRORS"), 100_000
        ),
        max_daily_emails=_parse_int(
            os.getenv("MAX_DAILY_EMAILS"), default_daily_emails
        ),
        r2_endpoint_url=os.getenv("R2_ENDPOINT_URL", "").strip(),
        r2_bucket_name=os.getenv("R2_BUCKET_NAME", "").strip(),
        r2_access_key_id=os.getenv("R2_ACCESS_KEY_ID", "").strip(),
        r2_secret_access_key=os.getenv("R2_SECRET_ACCESS_KEY", "").strip(),
        max_upload_size_mb=_parse_int(
            os.getenv("MAX_UPLOAD_SIZE_MB"), profile.max_upload_size_mb
        ),
        chunksize=profile.chunksize,
        max_rows=_parse_int(os.getenv("MAX_ROWS"), profile.max_rows),
        max_single_df_memory_mb=profile.max_single_df_memory_mb,
        max_cache_memory_mb=profile.max_cache_memory_mb,
        max_memory_datasets=profile.max_memory_datasets,
        max_concurrent_ingestions=profile.max_concurrent_ingestions,
        max_concurrent_auth_hashes=profile.max_concurrent_auth_hashes,
        argon2_memory_cost_kib=profile.argon2_memory_cost_kib,
        max_concurrent_analytics=profile.max_concurrent_analytics,
        max_user_datasets=profile.max_user_datasets,
        max_user_storage_mb=profile.max_user_storage_mb,
        max_global_storage_mb=profile.max_global_storage_mb,
    )


def validate_settings(cfg: Settings) -> None:
    """Enforce fail-fast startup security and profile invariants."""
    if cfg.environment not in VALID_ENVIRONMENTS:
        raise ValueError(f"Unsupported ENVIRONMENT: {cfg.environment}")
    if cfg.deployment_profile not in VALID_PROFILES:
        raise ValueError(f"Unsupported DEPLOYMENT_PROFILE: {cfg.deployment_profile}")
    if cfg.storage_backend not in VALID_STORAGE_BACKENDS:
        raise ValueError(f"Unsupported STORAGE_BACKEND: {cfg.storage_backend}")
    if cfg.email_backend not in VALID_EMAIL_BACKENDS:
        raise ValueError(f"Unsupported EMAIL_BACKEND: {cfg.email_backend}")
    if any("*" in origin for origin in cfg.cors_origins):
        raise ValueError("CORS_ORIGINS must never contain wildcard '*'.")

    if cfg.environment == "production":
        if not cfg.cookie_secure:
            raise ValueError("COOKIE_SECURE=true is mandatory when ENVIRONMENT=production.")
        if not cfg.cors_origins or any(
            not origin.startswith("https://") for origin in cfg.cors_origins
        ):
            raise ValueError("Production CORS_ORIGINS must contain HTTPS origins.")

    if cfg.require_proxy_secret and cfg.trusted_proxy_secret in PLACEHOLDER_SECRETS:
        raise ValueError(
            "TRUSTED_PROXY_SECRET must be set to a strong non-placeholder secret when REQUIRE_PROXY_SECRET=true."
        )

    if cfg.storage_backend == "r2":
        missing = [
            name
            for name, val in (
                ("R2_ENDPOINT_URL", cfg.r2_endpoint_url),
                ("R2_BUCKET_NAME", cfg.r2_bucket_name),
                ("R2_ACCESS_KEY_ID", cfg.r2_access_key_id),
                ("R2_SECRET_ACCESS_KEY", cfg.r2_secret_access_key),
            )
            if not val
        ]
        if missing:
            raise ValueError(
                f"STORAGE_BACKEND=r2 requires environment variables: {', '.join(missing)}"
            )


settings = load_settings()
