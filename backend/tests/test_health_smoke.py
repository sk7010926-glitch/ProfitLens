"""Phase 1 smoke test for FastAPI startup and /api/health endpoint."""

from fastapi.testclient import TestClient

from app.core.config import PROFILE_DEFAULTS, Settings
from app.main import app, create_app


def test_health_endpoint_returns_ok() -> None:
    """Verify the minimal FastAPI app starts and serves /api/health with upload limit."""
    client = TestClient(app)
    response = client.get("/api/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "profitlens-api"
    assert isinstance(payload["max_upload_size_mb"], int)
    assert payload["max_upload_size_mb"] > 0

    demo_profile = PROFILE_DEFAULTS["CLOUD_512MB_DEMO"]
    demo_app = create_app(
        Settings(
            deployment_profile="CLOUD_512MB_DEMO",
            max_upload_size_mb=demo_profile.max_upload_size_mb,
        )
    )
    demo_resp = TestClient(demo_app).get("/api/health")
    assert demo_resp.status_code == 200
    assert demo_resp.json()["max_upload_size_mb"] == 5
