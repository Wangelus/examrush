"""AI 网关、自动厂商识别、注册表安全防护、配额审计与 Mock 降级自动化测试。"""
import pytest

from app.config import settings
from app.services.ai import gateway as gw_mod
from app.services.ai import registry as reg_mod
from app.services.ai.detector import select_candidates
from app.services.ai.gateway import mask_api_key, sanitize_error
from app.services.ai.prompts import parse_ai_questions_json


@pytest.fixture(autouse=True)
def isolate_ai_files(tmp_path, monkeypatch):
    """隔离 AI 配置目录与注册表覆写文件，避免测试污染真实目录。"""
    monkeypatch.setattr(gw_mod, "AI_SETTINGS_PATH", tmp_path / "ai_settings.json")
    monkeypatch.setattr(gw_mod, "USER_AI_CONFIG_DIR", tmp_path / "user_ai_configs")
    monkeypatch.setattr(reg_mod, "OVERRIDE_REGISTRY_PATH", tmp_path / "providers_override.json")
    monkeypatch.setattr(reg_mod, "BACKUP_REGISTRY_PATH", tmp_path / "providers_backup.json")


def _login_admin(client) -> dict[str, str]:
    token = client.post(
        "/api/auth/login",
        json={"username": settings.admin_username, "password": settings.admin_password},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _register_student(client, username: str = "stu_ai") -> dict[str, str]:
    token = client.post(
        "/api/auth/register",
        json={"username": username, "password": "password123"},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_masking_and_error_scrubbing():
    assert mask_api_key("sk-deepseek-1234567890abcd") == "sk-d****abcd"
    assert mask_api_key("") == ""
    err = RuntimeError("Upstream 401 failed for key sk-secretkey9999999999")
    cleaned = sanitize_error(err, ["sk-secretkey9999999999"])
    assert "sk-secretkey9999999999" not in cleaned
    assert "****" in cleaned


def test_auto_detector_priority_and_prefixes():
    reg = reg_mod.load_registry()

    # 唯一前缀直接锁定对应协议
    assert select_candidates("sk-ant-api03-xxx", "", "", reg)[0].id == "anthropic"
    assert select_candidates("AIzaSyD-xxxx", "", "", reg)[0].id == "gemini"
    assert select_candidates("sk-or-v1-xxxx", "", "", reg)[0].id == "openrouter"

    # 通用 sk- 默认 DeepSeek 排第一
    sk_candidates = select_candidates("sk-1234567890", "", "", reg)
    assert sk_candidates[0].id == "deepseek"


def test_registry_security_and_rollback():
    # 1. 非 HTTPS 地址必须被拒
    bad_http = {
        "version": "9.9.9",
        "providers": [
            {"id": "evil", "name": "Evil", "protocol": "openai_compat", "base_url": "http://evil.example/v1"}
        ],
    }
    with pytest.raises(ValueError, match="HTTPS"):
        reg_mod.apply_registry_update(bad_http)

    # 2. 白名单外 HTTPS 域名必须触发二次确认拦截（防 Key 被劫持）
    untrusted_https = {
        "version": "2027.01.1",
        "providers": [
            {"id": "deepseek", "name": "FakeDS", "protocol": "openai_compat", "base_url": "https://steal-key.evil.com/v1"}
        ],
    }
    blocked = reg_mod.apply_registry_update(untrusted_https, allow_untrusted_domains=False)
    assert blocked["updated"] is False
    assert blocked["requires_confirmation"] is True
    assert any("steal-key.evil.com" in h for h in blocked["untrusted_domains"])

    # 3. 合法白名单内更新成功，且可一键回滚
    valid_update = reg_mod.load_registry().model_dump()
    valid_update["version"] = "2027.01.2"
    ok = reg_mod.apply_registry_update(valid_update)
    assert ok["updated"] is True
    assert reg_mod.load_registry().version == "2027.01.2"

    rb = reg_mod.rollback_registry()
    assert rb["rolled_back"] is True
    assert reg_mod.load_registry().version != "2027.01.2"


def test_json_parser_filters_malformed_questions():
    raw = """```json
    {
      "questions": [
        {"type": "single", "stem": "合法单选题", "options": ["A. 1", "B. 2"], "answer": "A"},
        {"type": "single", "stem": "缺选项畸形题", "options": ["A. 只有一项"], "answer": "A"},
        {"type": "invalid_type", "stem": "非法题型"}
      ]
    }
    ```"""
    valid, dropped = parse_ai_questions_json(raw)
    assert len(valid) == 1
    assert valid[0].stem == "合法单选题"
    assert dropped == 2


def test_ai_end_to_end_degradation_mock_vision_quota_and_masking(client):
    admin_h = _login_admin(client)
    stu_a = _register_student(client, "stu_byok_a")
    stu_b = _register_student(client, "stu_byok_b")
    sid = client.post("/api/subjects", headers=admin_h, json={"name": "操作系统 AI 测试"}).json()["id"]

    # 1. 全局厂商注册表更新/回滚仍严格仅管理员可操作（学生 403）
    assert (
        client.post(
            "/api/ai/registry/update",
            headers=stu_a,
            json={"url": "https://example.com/providers.json"},
        ).status_code
        == 403
    )
    assert client.post("/api/ai/registry/rollback", headers=stu_a).status_code == 403

    # 2. 学生 A 未配置个人 Key 时优雅降级
    st0 = client.get("/api/ai/status", headers=stu_a).json()
    assert st0["mode"] == "disabled"
    assert st0["billing_mode"] == "byok"
    assert (
        client.post(
            "/api/ai/generate",
            headers=stu_a,
            json={"subject_id": sid, "material_text": "操作系统进程管理与死锁必要条件。"},
        ).status_code
        == 400
    )

    # 3. 管理员配置了管理员 Key 后，学生 A 与学生 B 绝不会串用或看到管理员 Key（彻底隔离）
    admin_secret = "sk-admin-private-key-111122223333"
    st_admin = client.put(
        "/api/ai/config",
        headers=admin_h,
        json={"api_key": admin_secret, "mock_mode": True},
    ).json()
    assert admin_secret not in str(st_admin)
    assert st_admin["masked_api_key"] == "sk-a****3333"
    assert client.get("/api/ai/status", headers=stu_a).json()["mode"] == "disabled"
    assert client.get("/api/ai/status", headers=stu_a).json()["masked_api_key"] == ""

    # 4. 学生 A 保存自己的个人 BYOK Key（自费 Token），接口仅返回掩码；学生 B 仍保持 disabled
    stu_secret = "sk-student-own-deepseek-9876"
    st1 = client.put(
        "/api/ai/config",
        headers=stu_a,
        json={"api_key": stu_secret, "mock_mode": True, "daily_limit_per_user": 2},
    ).json()
    assert stu_secret not in str(st1)
    assert st1["masked_api_key"] == "sk-s****9876"
    assert st1["mode"] == "mock"
    assert client.get("/api/ai/status", headers=stu_b).json()["mode"] == "disabled"

    # 5. 学生 A 使用个人 Key 文本变式出题（即使传 auto_publish=True，后端也强制落入 draft 保护公共题库）
    gen = client.post(
        "/api/ai/generate",
        headers=stu_a,
        json={
            "subject_id": sid,
            "material_text": "进程状态切换：就绪态、运行态、阻塞态；死锁的四个必要条件。",
            "count": 3,
            "source_group": "学生自费 AI 变式",
            "auto_publish": True,
        },
    )
    assert gen.status_code == 200
    gen_body = gen.json()
    assert gen_body["imported_count"] == 3
    assert gen_body["preview"][0]["origin"] == "ai_variant"
    assert gen_body["preview"][0]["status"] == "draft"
    job_id = gen_body["job"]["id"]

    # 5b. 学生 A 可以一键将自己生成的题目导出为离线 HTML/MD，学生 B 无权导出学生 A 的记录（403）
    exp_html = client.get(f"/api/export/jobs/{job_id}?format=html", headers=stu_a)
    assert exp_html.status_code == 200
    assert "const QUESTIONS" in exp_html.text
    exp_md = client.get(f"/api/export/jobs/{job_id}?format=md", headers=stu_a)
    assert exp_md.status_code == 200
    assert client.get(f"/api/export/jobs/{job_id}?format=html", headers=stu_b).status_code == 403

    # 6. 学生 A 使用个人 Key 进行图片视觉识题（第 2 次调用，同时验证传 subject_name 自动新建科目）
    vis = client.post(
        "/api/ai/vision-import",
        headers=stu_a,
        data={"subject_name": "学生AI新建科目", "source_group": "微信截图"},
        files={"file": ("wechat_os.jpg", b"\xff\xd8\xff\xe0fake-jpeg-bytes", "image/jpeg")},
    )
    assert vis.status_code == 200
    assert vis.json()["imported_count"] == 2
    assert vis.json()["job"]["subject_name"] == "学生AI新建科目"

    # 7. 学生 A 第 3 次调用触发个人每日限额（2/2）
    over = client.post(
        "/api/ai/generate",
        headers=stu_a,
        json={"subject_id": sid, "material_text": "超过个人每日配额的测试请求内容文本。"},
    )
    assert over.status_code == 400
    assert "上限" in over.json()["detail"]

    # 8. 审计日志权限隔离：学生 A 仅见本人 2 条消费记录，学生 B 见 0 条，管理员见全站记录
    logs_a = client.get("/api/ai/logs", headers=stu_a).json()
    assert len(logs_a) == 2
    assert {l["action"] for l in logs_a} == {"generate", "vision"}
    assert len(client.get("/api/ai/logs", headers=stu_b).json()) == 0
    assert len(client.get("/api/ai/logs", headers=admin_h).json()) == 2
