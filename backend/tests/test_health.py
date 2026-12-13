from fastapi.testclient import TestClient

from app.main import app


def test_health_reports_each_dependency():
    r = TestClient(app).get("/api/v1/health")
    body = r.json()
    assert set(body["checks"]) == {"api", "postgres", "redis", "minio"}
    assert body["checks"]["api"] == "ok"
    assert r.status_code in (200, 503)


def test_unknown_route_uses_uniform_error_shape():
    r = TestClient(app).get("/api/v1/nope")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"
