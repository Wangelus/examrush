"""Skill HTML 双向打通（导入 9.html + 导出离线单文件 HTML + 往返一致性）与统计看板自动化测试。"""
from pathlib import Path

from app.config import settings


def _login_admin(client) -> dict[str, str]:
    token = client.post(
        "/api/auth/login",
        json={"username": settings.admin_username, "password": settings.admin_password},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _register_student(client, username: str = "stu_stats") -> dict[str, str]:
    token = client.post(
        "/api/auth/register",
        json={"username": username, "password": "password123"},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_offline_html_export_and_roundtrip_reimport(client):
    admin_h = _login_admin(client)
    sid1 = client.post("/api/subjects", headers=admin_h, json={"name": "操作系统离线包测试"}).json()["id"]

    # 故意在题干放一个 "</script>" 测试防脚本闭合转义
    client.post(
        "/api/questions",
        headers=admin_h,
        json={
            "subject_id": sid1,
            "type": "single",
            "stem": "测试防注入 </script> 单选题",
            "options": ["A. 选项1", "B. 选项2"],
            "answer": "B",
            "explanation": "解析内容",
            "source_group": "真题卷",
            "status": "published",
        },
    )
    client.post(
        "/api/questions",
        headers=admin_h,
        json={
            "subject_id": sid1,
            "type": "judge",
            "stem": "离线 HTML 不依赖外部 CDN。",
            "answer": True,
            "source_group": "真题卷",
            "status": "published",
        },
    )

    # 1. 导出离线单文件 HTML
    resp = client.get(f"/api/export/subjects/{sid1}/offline-html", headers=admin_h)
    assert resp.status_code == 200
    assert "text/html" in resp.headers["content-type"]
    html_text = resp.text
    assert "const QUESTIONS =" in html_text
    # 零外部 CDN
    assert "<script src=" not in html_text
    assert "cdn.jsdelivr" not in html_text
    # 防 script 标签闭合转义生效
    assert "测试防注入 <\\/script> 单选题" in html_text

    # 2. 往返测试：把刚导出的 HTML 再导入到一个新科目中，应完整还原 2 题
    sid2 = client.post("/api/subjects", headers=admin_h, json={"name": "往返导入验证科目"}).json()["id"]
    reimp = client.post(
        "/api/imports/upload",
        headers=admin_h,
        data={"subject_id": str(sid2), "source_group": "回流测试", "auto_publish": "true"},
        files={"file": ("offline.html", html_text.encode("utf-8"), "text/html")},
    )
    assert reimp.status_code == 200
    body = reimp.json()
    assert body["job"]["method"] == "skill_html"
    assert body["imported_count"] == 2
    assert body["type_summary"] == {"single": 1, "judge": 1}


def test_real_skill_9_html_import_if_present(client):
    """若工作区存在真实 9.html（Skill 生成的操作系统讲义），验证 145 题 100% 安全抽取。"""
    sample_html = Path(__file__).resolve().parents[3] / "网页示例" / "9.html"
    if not sample_html.exists():
        return

    admin_h = _login_admin(client)
    sid = client.post("/api/subjects", headers=admin_h, json={"name": "操作系统(Skill讲义导入)"}).json()["id"]
    res = client.post(
        "/api/imports/upload",
        headers=admin_h,
        data={"subject_id": str(sid), "source_group": "操作系统讲义", "auto_publish": "false"},
        files={"file": ("9.html", sample_html.read_bytes(), "text/html")},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["job"]["method"] == "skill_html"
    assert body["imported_count"] == 145
    assert body["type_summary"] == {"single": 80, "blank": 35, "subjective": 30}


def test_stats_overview_student_vs_admin(client):
    admin_h = _login_admin(client)
    stu_h = _register_student(client)
    sid = client.post("/api/subjects", headers=admin_h, json={"name": "统计测试科目"}).json()["id"]

    q1 = client.post(
        "/api/questions",
        headers=admin_h,
        json={"subject_id": sid, "type": "single", "stem": "S1", "options": ["A. 1", "B. 2"], "answer": "A", "status": "published"},
    ).json()
    q2 = client.post(
        "/api/questions",
        headers=admin_h,
        json={"subject_id": sid, "type": "judge", "stem": "J1", "answer": True, "status": "published"},
    ).json()

    # 学生做对 1 题、做错 1 题，完成 1 次模拟考
    client.post("/api/practice/check", headers=stu_h, json={"question_id": q1["id"], "user_answer": "A"})
    client.post("/api/practice/check", headers=stu_h, json={"question_id": q2["id"], "user_answer": False})
    exam = client.post("/api/exams/start", headers=stu_h, json={"subject_id": sid, "question_count": 2}).json()
    client.post(
        f"/api/exams/{exam['id']}/submit",
        headers=stu_h,
        json={"duration_sec": 30, "answers": {str(q1["id"]): "A", str(q2["id"]): True}},
    )

    stu_stats = client.get("/api/stats/overview", headers=stu_h).json()
    assert stu_stats["kpis"]["total_answered"] == 4  # 练习 2 + 模考 2
    assert stu_stats["kpis"]["overall_accuracy"] == 75.0
    assert stu_stats["kpis"]["exam_count"] == 1
    assert stu_stats["kpis"]["avg_exam_score"] == 100.0
    assert len(stu_stats["daily_trend"]) == 7
    assert stu_stats["platform"] is None

    admin_stats = client.get("/api/stats/overview", headers=admin_h).json()
    assert admin_stats["platform"] is not None
    assert admin_stats["platform"]["published_questions"] == 2
