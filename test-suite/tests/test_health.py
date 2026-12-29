from app.main import FRONTEND_DIST_DIR


def test_health_ok(client):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert set(body["tables"]) == {"user", "subject", "question", "study_material"}
    assert body["tables"]["user"] >= 1


def test_spa_hosting_and_api_404(client):
    # 未知 /api 路径必须返回 JSON 404，不能被 SPA 路由吞掉
    api_404 = client.get("/api/nonexistent-endpoint")
    assert api_404.status_code == 404

    # 若前端已打包，根路径与前端子路由（如刷新 /practice）都应返回 index.html
    if (FRONTEND_DIST_DIR / "index.html").exists():
        root = client.get("/")
        assert root.status_code == 200
        assert "ExamRush" in root.text

        sub = client.get("/practice")
        assert sub.status_code == 200
        assert "ExamRush" in sub.text
