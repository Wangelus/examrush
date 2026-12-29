def test_health_ok(client):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert set(body["tables"]) == {"user", "subject", "question"}
    # 默认管理员在初始化时自动创建，因此 user 表至少有 1 条记录
    assert body["tables"]["user"] >= 1
