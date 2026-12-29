"""多班/跨层次聚合比对、分考纲域高频重要度排序、频率分布与学生自主定制导出自动化测试。"""
from app.config import settings


def _login_admin(client) -> dict[str, str]:
    token = client.post(
        "/api/auth/login",
        json={"username": settings.admin_username, "password": settings.admin_password},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _reg_stu(client, username: str) -> dict[str, str]:
    token = client.post(
        "/api/auth/register",
        json={"username": username, "password": "password123"},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_multiclass_compare_exam_scope_importance_and_custom_export(client):
    admin_h = _login_admin(client)
    stu_h = _reg_stu(client, "stu_hf_export")
    sid = client.post("/api/subjects", headers=admin_h, json={"name": "操作系统高频测试"}).json()["id"]

    q_common_all = """1. 进程阻塞后 I/O 完成操作系统必做什么？
A. 降低优先级
B. 改为就绪态
【答案】B
【解析】唤醒后进入就绪态。"""

    q_benke_2 = """2. 一次性分配资源破坏死锁哪个必要条件？
A. 互斥
B. 请求和保持
【答案】B"""

    q_zhuanke_only = """3. 专科专有题：Windows 任务管理器快捷键是什么？
A. Ctrl+Shift+Esc
B. Alt+F4
【答案】A"""

    def upload_mat(title, level, major, cls, text):
        return client.post(
            "/api/community/materials/text",
            headers=stu_h,
            json={
                "subject_id": sid,
                "title": title,
                "semester": "2026-2027-1",
                "education_level": level,
                "major": major,
                "teacher_name": "张忱",
                "class_name": cls,
                "stage": "期末划重点",
                "content_md": "一、单选题\n" + text,
            },
        ).json()["material"]["id"]

    # 3 个本科计科班 + 1 个专科计应班（共 4 份）
    m1 = upload_mat("计科1班划重点", "本科", "计算机科学与技术", "计科1班", q_common_all + "\n\n" + q_benke_2)
    m2 = upload_mat("计科2班划重点", "本科", "计算机科学与技术", "计科2班", q_common_all + "\n\n" + q_benke_2 + "\n\n4. 计科2班独有题？\nA. 1\nB. 2\n【答案】A")
    m3 = upload_mat("计科3班划重点", "本科", "计算机科学与技术", "计科3班", q_common_all)
    m4 = upload_mat("计应1班划重点", "专科", "计算机应用技术", "计应1班", q_common_all + "\n\n" + q_zhuanke_only)

    # 1. 四份资料同时聚合比对（支持 2~10 份 + 本专跨层次共同命中识别）
    cmp_res = client.post(
        "/api/community/materials/compare",
        headers=stu_h,
        json={"material_ids": [m1, m2, m3, m4]},
    )
    assert cmp_res.status_code == 200
    body = cmp_res.json()
    assert body["total_materials"] == 4
    assert body["same_exam_scope"] is False
    assert body["summary"]["full_overlap_count"] == 1
    assert body["full_overlap"][0]["hit_count"] == 4
    assert body["full_overlap"][0]["is_cross_scope"] is True
    assert set(body["full_overlap"][0]["hit_levels"]) == {"本科", "专科"}
    assert body["summary"]["partial_overlap_count"] == 1
    assert body["partial_overlap"][0]["hit_count"] == 2

    # 2. 依次拆题入库（题目级去重 + 自动写入 4 个班的 question_mention）
    for mid in (m1, m2, m3, m4):
        ex = client.post(
            f"/api/community/materials/{mid}/extract-to-bank",
            headers=admin_h,
            json={"auto_publish": True},
        )
        assert ex.status_code == 200

    # 3. 本科计科学生按「🔥 高频优先」拉题：
    # - q_common_all（3本科班 + 1专科参考）得分 4*3 + 0.5*1 = 12.5 → 排第 1，tier="must"
    # - q_benke_2（2本科班）得分 4*2 = 8.0 → 排第 2，tier="high"
    # - q_zhuanke_only（仅专科）得分 0.5 → tier="ref"，不会误标高权重！
    prac = client.get(
        "/api/practice/questions",
        headers=stu_h,
        params={
            "subject_id": sid,
            "mode": "important",
            "education_level": "本科",
            "major": "计算机科学与技术",
            "teacher_name": "张忱",
        },
    ).json()
    items = prac["items"]
    assert len(items) == 4
    assert items[0]["importance_tier"] == "must"
    assert items[0]["importance_score"] == 12.5
    assert items[1]["importance_tier"] == "high"
    assert items[1]["importance_score"] == 8.0
    zhuanke_item = next(i for i in items if "专科专有题" in i["stem"])
    assert zhuanke_item["importance_tier"] == "ref"
    assert zhuanke_item["importance_score"] == 0.5

    # 开启 strict_scope=True：彻底隔离专科专有题，只剩 3 道本科划题
    strict_prac = client.get(
        "/api/practice/questions",
        headers=stu_h,
        params={
            "subject_id": sid,
            "mode": "important",
            "education_level": "本科",
            "major": "计算机科学与技术",
            "strict_scope": True,
        },
    ).json()
    assert strict_prac["total"] == 3
    assert all("专科专有题" not in i["stem"] for i in strict_prac["items"])

    # 4. 高频考点频率分布接口
    hf = client.get(
        "/api/stats/high-frequency",
        headers=stu_h,
        params={"subject_id": sid, "education_level": "本科", "major": "计算机科学与技术"},
    ).json()
    dist_map = {d["tier"]: d["count"] for d in hf["distribution"]}
    assert dist_map["must"] == 1
    assert dist_map["high"] == 1
    assert dist_map["normal"] == 1
    assert dist_map["ref"] == 1

    # 5. 学生自主定制导出：高频集 (HTML/MD)、错题本 (HTML/MD)、收藏夹 (MD)
    q0_id = items[0]["id"]
    client.post("/api/practice/check", headers=stu_h, json={"question_id": q0_id, "user_answer": "A"})  # 做错入错题本
    client.post(f"/api/practice/favorites/{q0_id}", headers=stu_h)  # 收藏

    exp_hf_html = client.get(
        "/api/export/custom",
        headers=stu_h,
        params={"scope": "high_freq", "format": "html", "subject_id": sid, "education_level": "本科"},
    )
    assert exp_hf_html.status_code == 200
    assert "const QUESTIONS =" in exp_hf_html.text

    exp_wb_md = client.get("/api/export/custom", headers=stu_h, params={"scope": "wrongbook", "format": "md"})
    assert exp_wb_md.status_code == 200
    assert "我的错题冲刺本" in exp_wb_md.text

    exp_fav_md = client.get("/api/export/custom", headers=stu_h, params={"scope": "favorites", "format": "md"})
    assert exp_fav_md.status_code == 200
    assert "我的收藏精选集" in exp_fav_md.text
