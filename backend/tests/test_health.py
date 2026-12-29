from fastapi.testclient import TestClient

from app.main import app


def test_health_ok():
    # with 语句会触发 lifespan（自动建表）
    with TestClient(app) as client:
        resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert set(body["tables"]) == {"user", "subject", "question"}
