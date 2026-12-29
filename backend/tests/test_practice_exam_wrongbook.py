"""自动判分引擎、练习模式、模拟考试与艾宾浩斯错题本自动化测试。"""
from app.config import settings
from app.services.grader import grade_answer


def _login_admin(client) -> dict[str, str]:
    token = client.post(
        "/api/auth/login",
        json={"username": settings.admin_username, "password": settings.admin_password},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _register_student(client, username: str = "stu_prac") -> dict[str, str]:
    token = client.post(
        "/api/auth/register",
        json={"username": username, "password": "password123"},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _seed_subject_with_5_types(client, admin_h) -> tuple[int, dict[str, int]]:
    sid = client.post("/api/subjects", headers=admin_h, json={"name": "操作系统刷题测试"}).json()["id"]
    samples = [
        ("single", "进程阻塞后唤醒进入什么状态？", ["A. 运行", "B. 就绪"], "B"),
        ("multi", "死锁必要条件包含？", ["A. 互斥", "B. 共享", "C. 循环等待"], ["A", "C"]),
        ("judge", "并行是指同一时刻发生。", [], True),
        ("blank", "1KB 索引块 16 位地址可放___个表项。", [], [["512", "512个"]]),
        ("subjective", "简述进程与线程的区别。", [], "进程是资源分配单位，线程是调度单位。"),
    ]
    ids: dict[str, int] = {}
    for q_type, stem, opts, ans in samples:
        q = client.post(
            "/api/questions",
            headers=admin_h,
            json={
                "subject_id": sid,
                "type": q_type,
                "stem": stem,
                "options": opts,
                "answer": ans,
                "explanation": "标准解析",
                "source_group": "单元测试",
                "status": "published",
            },
        ).json()
        ids[q_type] = q["id"]
    return sid, ids


def test_grader_unit_cases():
    assert grade_answer("single", "B", "b") is True
    assert grade_answer("single", "B", "A") is False
    assert grade_answer("multi", ["A", "C"], ["c", "a"]) is True
    assert grade_answer("multi", ["A", "C"], ["A"]) is False
    assert grade_answer("judge", True, "正确") is True
    assert grade_answer("judge", False, True) is False
    assert grade_answer("blank", [["512", "512个"], ["LRU"]], [" ５１２个 ", "lru"]) is True
    assert grade_answer("blank", [["512"]], ["256"]) is False
    assert grade_answer("subjective", "参考要点", "我的回答") is None


def test_practice_wrongbook_ebbinghaus_and_favorites(client):
    admin_h = _login_admin(client)
    stu_h = _register_student(client, "stu_ebbinghaus")
    sid, qids = _seed_subject_with_5_types(client, admin_h)

    # 1. 拉取练习题，验证不泄露答案
    plist = client.get("/api/practice/questions", headers=stu_h, params={"subject_id": sid}).json()
    assert plist["total"] == 5
    assert "answer" not in plist["items"][0]
    assert "explanation" not in plist["items"][0]

    # 2. 故意做错单选题 → 自动加入错题本 (stage=0)
    wrong_res = client.post(
        "/api/practice/check",
        headers=stu_h,
        json={"question_id": qids["single"], "user_answer": "A"},
    ).json()
    assert wrong_res["is_correct"] is False
    assert wrong_res["wrong_book_added"] is True
    assert wrong_res["wrong_book_stage"] == 0

    wb = client.get("/api/wrongbook", headers=stu_h).json()
    assert wb["active_count"] == 1

    # 3. 连续答对 5 次 → 艾宾浩斯阶段 0→1→2→3→4→5，第 5 次自动标为 mastered
    for expected_stage in range(1, 6):
        ok_res = client.post(
            "/api/practice/check",
            headers=stu_h,
            json={"question_id": qids["single"], "user_answer": "B"},
        ).json()
        assert ok_res["is_correct"] is True
        assert ok_res["wrong_book_stage"] == expected_stage
        assert ok_res["wrong_book_mastered"] is (expected_stage == 5)

    wb_after = client.get("/api/wrongbook", headers=stu_h).json()
    assert wb_after["active_count"] == 0
    assert wb_after["mastered_count"] == 1

    # 4. 主观题自评错 → 加入错题本
    sub_check = client.post(
        "/api/practice/check",
        headers=stu_h,
        json={"question_id": qids["subjective"], "user_answer": "瞎写的"},
    ).json()
    assert sub_check["needs_self_eval"] is True
    self_err = client.post(
        "/api/practice/self-eval",
        headers=stu_h,
        json={"question_id": qids["subjective"], "is_correct": False},
    ).json()
    assert self_err["wrong_book_added"] is True

    # 5. 收藏夹切换与筛选
    fav = client.post(f"/api/practice/favorites/{qids['multi']}", headers=stu_h).json()
    assert fav["favorited"] is True
    only_fav = client.get(
        "/api/practice/questions",
        headers=stu_h,
        params={"subject_id": sid, "only_favorited": True},
    ).json()
    assert only_fav["total"] == 1
    assert only_fav["items"][0]["id"] == qids["multi"]


def test_exam_flow_and_subjective_self_eval(client):
    admin_h = _login_admin(client)
    stu_h = _register_student(client, "stu_exam")
    sid, qids = _seed_subject_with_5_types(client, admin_h)

    # 1. 开始考试（抽取全部 5 题）
    exam = client.post(
        "/api/exams/start",
        headers=stu_h,
        json={"subject_id": sid, "question_count": 5, "duration_minutes": 20},
    ).json()
    assert exam["status"] == "ongoing"
    assert len(exam["questions"]) == 5
    # 考试未交卷前不暴露标准答案
    assert exam["questions"][0]["correct_answer"] is None

    # 2. 交卷：单选/多选/判断对，填空错，主观题待自评 → 初始得分 3/5 = 60.0
    graded = client.post(
        f"/api/exams/{exam['id']}/submit",
        headers=stu_h,
        json={
            "duration_sec": 120,
            "answers": {
                str(qids["single"]): "B",
                str(qids["multi"]): ["C", "A"],
                str(qids["judge"]): True,
                str(qids["blank"]): ["错误答案"],
                str(qids["subjective"]): "进程是资源单位，线程是调度单位",
            },
        },
    ).json()
    assert graded["status"] == "submitted"
    assert graded["score"] == 60.0
    assert graded["correct_count"] == 3
    assert graded["wrong_count"] == 1
    assert graded["pending_self_eval_count"] == 1

    # 重复交卷应被拒（400）
    assert client.post(f"/api/exams/{exam['id']}/submit", headers=stu_h, json={"answers": {}}).status_code == 400

    # 3. 填空做错应自动入错题本
    wb = client.get("/api/wrongbook", headers=stu_h).json()
    assert any(item["question_id"] == qids["blank"] for item in wb["items"])

    # 4. 主观题自评为对 → 总分实时重算为 4/5 = 80.0
    after_eval = client.post(
        f"/api/exams/{exam['id']}/self-eval",
        headers=stu_h,
        json={"question_id": qids["subjective"], "is_correct": True},
    ).json()
    assert after_eval["score"] == 80.0
    assert after_eval["pending_self_eval_count"] == 0
