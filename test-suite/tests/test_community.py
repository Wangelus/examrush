"""社区 Markdown 资料库、SHA-256 防冗余去重、赞踩众审、评论楼中楼、同考纲域比对与去重入库测试。"""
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


def test_community_dedup_voting_comments_and_download(client):
    admin_h = _login_admin(client)
    s1 = _reg_stu(client, "comm_stu1")
    s2 = _reg_stu(client, "comm_stu2")
    s3 = _reg_stu(client, "comm_stu3")
    sid = client.post("/api/subjects", headers=admin_h, json={"name": "操作系统社区测试"}).json()["id"]

    content = """一、单选题
1. 进程阻塞后唤醒进入什么状态？
A. 运行态
B. 就绪态
【答案】B
【解析】I/O 完成后进入就绪态。"""

    # 1. 计科1班学生上传
    r1 = client.post(
        "/api/community/materials/text",
        headers=s1,
        json={
            "subject_id": sid,
            "title": "计科1班期末划重点",
            "semester": "2026-2027-1",
            "education_level": "本科",
            "major": "计算机科学与技术",
            "teacher_name": "张忱",
            "class_name": "计科1班",
            "stage": "期末划重点",
            "content_md": content,
        },
    )
    assert r1.status_code == 201
    assert r1.json()["deduplicated"] is False
    mid = r1.json()["material"]["id"]

    # 2. 计科2班学生上传完全相同内容（多几个空格空行）→ 触发 SHA-256 防冗余合并
    r2 = client.post(
        "/api/community/materials/text",
        headers=s2,
        json={
            "subject_id": sid,
            "title": "计科2班期末划重点",
            "semester": "2026-2027-1",
            "education_level": "本科",
            "major": "计算机科学与技术",
            "teacher_name": "张忱",
            "class_name": "计科2班",
            "stage": "期末划重点",
            "content_md": "\n\n" + content + "   \n",
        },
    )
    assert r2.status_code == 201
    assert r2.json()["deduplicated"] is True
    assert r2.json()["material"]["id"] == mid
    assert r2.json()["material"]["confirmation_count"] == 2

    # 3. 3 位同学点赞 → 净赞达到 3 自动升级为 verified（社区精选）
    for h in (s1, s2, s3):
        v = client.post(f"/api/community/materials/{mid}/vote", headers=h, json={"value": 1}).json()
    assert v["upvotes"] == 3
    assert v["review_status"] == "verified"

    # 4. 评论与楼中楼回复
    c1 = client.post(
        f"/api/community/materials/{mid}/comments",
        headers=s2,
        json={"content": "第1题已核对教材无误", "tag": "verified"},
    ).json()
    c2 = client.post(
        f"/api/community/materials/{mid}/comments",
        headers=s1,
        json={"content": "感谢核对！", "parent_id": c1["id"], "tag": "general"},
    ).json()
    assert c2["parent_id"] == c1["id"]

    detail = client.get(f"/api/community/materials/{mid}", headers=s1).json()
    assert len(detail["comments"]) == 1
    assert len(detail["comments"][0]["replies"]) == 1

    # 5. 下载标准化 Markdown
    dl = client.get(f"/api/community/materials/{mid}/download-md", headers=s3)
    assert dl.status_code == 200
    assert "计科1班期末划重点" in dl.text


def test_community_scope_compare_and_question_dedup_extraction(client):
    admin_h = _login_admin(client)
    s1 = _reg_stu(client, "cmp_stu1")
    sid = client.post("/api/subjects", headers=admin_h, json={"name": "操作系统比对测试"}).json()["id"]

    md_class1 = """一、单选题
1. 进程阻塞后唤醒进入什么状态？
A. 运行态
B. 就绪态
【答案】B

2. 预防死锁中一次性分配资源破坏哪个条件？
A. 互斥
B. 请求和保持
【答案】B"""

    md_class2 = """一、单选题
1. 进程阻塞后唤醒进入什么状态？
A. 运行态
B. 就绪态
【答案】B

2. 文件系统的主要目的是什么？
A. 按名存取
B. 提高网速
【答案】A"""

    md_zhuanke = """一、单选题
1. 操作系统属于应用软件还是系统软件？
A. 应用软件
B. 系统软件
【答案】B"""

    m1 = client.post(
        "/api/community/materials/text",
        headers=s1,
        json={
            "subject_id": sid,
            "title": "本科计科1班划重点",
            "education_level": "本科",
            "major": "计算机科学与技术",
            "teacher_name": "张忱",
            "class_name": "计科1班",
            "content_md": md_class1,
        },
    ).json()["material"]["id"]

    m2 = client.post(
        "/api/community/materials/text",
        headers=s1,
        json={
            "subject_id": sid,
            "title": "本科计科2班划重点",
            "education_level": "本科",
            "major": "计算机科学与技术",
            "teacher_name": "张忱",
            "class_name": "计科2班",
            "content_md": md_class2,
        },
    ).json()["material"]["id"]

    m3 = client.post(
        "/api/community/materials/text",
        headers=s1,
        json={
            "subject_id": sid,
            "title": "专科计应1班划重点",
            "education_level": "专科",
            "major": "计算机应用技术",
            "teacher_name": "张忱",
            "class_name": "计应1班",
            "content_md": md_zhuanke,
        },
    ).json()["material"]["id"]

    # 1. 同考纲域双班比对：命中 1 道共同题，无跨卷警告
    cmp_same = client.post(
        "/api/community/materials/compare",
        headers=s1,
        json={"material_a_id": m1, "material_b_id": m2},
    ).json()
    assert cmp_same["same_exam_scope"] is True
    assert cmp_same["same_teacher"] is True
    assert cmp_same["scope_warning"] == ""
    assert cmp_same["common_count"] == 1
    assert cmp_same["overlap_rate"] == 50.0

    # 2. 本科 vs 专科跨考纲域比对：必须给出 scope_warning 隔离提醒
    cmp_diff = client.post(
        "/api/community/materials/compare",
        headers=s1,
        json={"material_a_id": m1, "material_b_id": m3},
    ).json()
    assert cmp_diff["same_exam_scope"] is False
    assert "不属于同一同卷考纲域" in cmp_diff["scope_warning"]

    # 3. 管理员先后把 m1、m2 拆题入库：m2 中重复的第 1 题应自动去重合并（零题干冗余）
    ex1 = client.post(
        f"/api/community/materials/{m1}/extract-to-bank",
        headers=admin_h,
        json={"auto_publish": True},
    ).json()
    assert ex1["created_count"] == 2
    assert ex1["dedup_linked_count"] == 0

    ex2 = client.post(
        f"/api/community/materials/{m2}/extract-to-bank",
        headers=admin_h,
        json={"auto_publish": True},
    ).json()
    assert ex2["created_count"] == 1
    assert ex2["dedup_linked_count"] == 1
    # 最终科目总题数应为 3（而非 4）
    subj = client.get(f"/api/subjects/{sid}").json()
    assert subj["published_count"] == 3


def test_community_auto_create_and_reuse_subject(client):
    """分享社区资料时输入不存在的新科目名应自动创建，再次输入同名科目应复用而非重复建表。"""
    s1 = _reg_stu(client, "subj_create_stu1")

    # 1. 粘贴文本模式：直接传 subject_name 新建科目
    r1 = client.post(
        "/api/community/materials/text",
        headers=s1,
        json={
            "subject_name": "计算机网络",
            "title": "计网期末重点整理（计科1班）",
            "semester": "2026-2027-1",
            "education_level": "本科",
            "major": "计算机科学与技术",
            "teacher_name": "李老师",
            "class_name": "计科1班",
            "stage": "期末划重点",
            "content_md": "一、单选题\n1. TCP 协议位于 OSI 七层模型的哪一层？\nA. 网络层\nB. 传输层\n【答案】B",
        },
    )
    assert r1.status_code == 201
    created_sid = r1.json()["material"]["subject_id"]
    assert r1.json()["material"]["subject_name"] == "计算机网络"

    # 2. 上传文件模式：传同名 subject_name（含多余空格），应复用同一个 subject_id
    r2 = client.post(
        "/api/community/materials/upload",
        headers=s1,
        data={
            "subject_name": "  计算机网络  ",
            "title": "计网期中复习笔记",
            "semester": "2026-2027-1",
            "education_level": "本科",
            "major": "计算机科学与技术",
            "stage": "期中考试",
        },
        files={"file": ("net_notes.md", "# 计网复习\n\nUDP 是无连接、不可靠的传输层协议。".encode("utf-8"), "text/markdown")},
    )
    assert r2.status_code == 201
    assert r2.json()["material"]["subject_id"] == created_sid

    # 3. 验证科目列表中仅存在 1 个「计算机网络」
    all_subjs = client.get("/api/subjects").json()
    net_subjs = [s for s in all_subjs if s["name"] == "计算机网络"]
    assert len(net_subjs) == 1
    assert net_subjs[0]["id"] == created_sid
