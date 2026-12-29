"""题库 CRUD、草稿审核发布与多格式资料导入自动化测试。"""
from io import BytesIO
from pathlib import Path

from docx import Document

from app.config import settings


def _login(client, username: str, password: str) -> dict[str, str]:
    token = client.post("/api/auth/login", json={"username": username, "password": password}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _register_student(client, username: str = "stu_bank") -> dict[str, str]:
    token = client.post("/api/auth/register", json={"username": username, "password": "password123"}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_subject_and_question_crud_with_draft_visibility(client):
    admin_h = _login(client, settings.admin_username, settings.admin_password)
    stu_h = _register_student(client)

    # 学生不能创建科目（403）
    assert client.post("/api/subjects", headers=stu_h, json={"name": "越权科目"}).status_code == 403

    # 管理员创建科目
    subj = client.post("/api/subjects", headers=admin_h, json={"name": "计算机操作系统", "description": "期末冲刺"}).json()
    sid = subj["id"]
    assert subj["published_count"] == 0
    assert subj["draft_count"] == 0

    # 创建 1 道草稿题、1 道已发布题
    q_draft = client.post(
        "/api/questions",
        headers=admin_h,
        json={
            "subject_id": sid,
            "type": "single",
            "stem": "草稿测试题",
            "options": ["A. 1", "B. 2"],
            "answer": "A",
            "status": "draft",
        },
    ).json()
    client.post(
        "/api/questions",
        headers=admin_h,
        json={
            "subject_id": sid,
            "type": "judge",
            "stem": "正式发布题",
            "answer": True,
            "status": "published",
        },
    )

    # 科目计数应准确
    subj_after = client.get(f"/api/subjects/{sid}").json()
    assert subj_after["published_count"] == 1
    assert subj_after["draft_count"] == 1

    # 学生查询题目：即使传 status=draft 也只能看到已发布题
    stu_list = client.get("/api/questions", headers=stu_h, params={"subject_id": sid, "status": "draft"}).json()
    assert stu_list["total"] == 1
    assert stu_list["items"][0]["status"] == "published"

    # 管理员批量发布草稿
    pub = client.post("/api/questions/batch-publish", headers=admin_h, json={"ids": [q_draft["id"]]}).json()
    assert pub["published"] == 1
    assert client.get(f"/api/subjects/{sid}").json()["published_count"] == 2


def test_text_and_docx_rule_import(client):
    admin_h = _login(client, settings.admin_username, settings.admin_password)
    sid = client.post("/api/subjects", headers=admin_h, json={"name": "操作系统导入测试"}).json()["id"]

    # 1. 纯文本粘贴导入（覆盖单选、多选、判断、填空）
    sample_text = """
一、单选题
1. 操作系统的基本特征不包括？
A. 并发  B. 共享  C. 虚拟  D. 串行
【答案】D
【解析】四大特征是并发、共享、虚拟、异步。

二、多选题
2. 产生死锁的必要条件包括？
A. 互斥
B. 请求和保持
C. 不可剥夺
D. 循环等待
【答案】ABCD

三、判断题
3. 用户级线程由操作系统内核直接调度。
【答案】错
【解析】用户级线程由用户空间线程库管理。

四、填空题
4. 进程的三种基本状态是就绪态、运行态和___。
【答案】阻塞态
"""
    text_res = client.post(
        "/api/imports/text",
        headers=admin_h,
        json={"subject_id": sid, "source_group": "期末速记", "content": sample_text, "auto_publish": False},
    )
    assert text_res.status_code == 200
    body = text_res.json()
    assert body["imported_count"] == 4
    assert body["type_summary"] == {"single": 1, "multi": 1, "judge": 1, "blank": 1}

    # 2. 构造含表格的 .docx 文件上传导入
    doc = Document()
    doc.add_paragraph("二、综合应用题")
    doc.add_paragraph("22. 某系统空闲分区表如下，求最佳适应算法结果。")
    tbl = doc.add_table(rows=2, cols=3)
    for idx, val in enumerate(["分区号", "大小", "始址"]):
        tbl.rows[0].cells[idx].text = val
    for idx, val in enumerate(["1", "32KB", "100K"]):
        tbl.rows[1].cells[idx].text = val
    doc.add_paragraph("【答案】剩余 12KB")
    doc.add_paragraph("【解析】选最小满足分区。")
    buf = BytesIO()
    doc.save(buf)

    up_res = client.post(
        "/api/imports/upload",
        headers=admin_h,
        data={"subject_id": str(sid), "source_group": "单元测试", "auto_publish": "false"},
        files={
            "file": (
                "os_test.docx",
                buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert up_res.status_code == 200
    up_body = up_res.json()
    assert up_body["imported_count"] == 1
    assert "| 分区号 | 大小 | 始址 |" in up_body["preview"][0]["stem"]

    # 导入历史应记录 2 次任务
    jobs = client.get("/api/imports", headers=admin_h).json()
    assert len(jobs) == 2

    # 按导入任务一键发布
    pub = client.post(
        "/api/questions/batch-publish",
        headers=admin_h,
        json={"import_job_id": up_body["job"]["id"]},
    ).json()
    assert pub["published"] == 1


def test_real_os_docx_if_present(client):
    """若工作区存在真实《操作系统单元测试复习整理.docx》，验证 27 题 100% 完整导入。"""
    sample_docx = Path(__file__).resolve().parents[3] / "网页示例" / "操作系统单元测试复习整理.docx"
    if not sample_docx.exists():
        return

    admin_h = _login(client, settings.admin_username, settings.admin_password)
    sid = client.post("/api/subjects", headers=admin_h, json={"name": "计算机操作系统(真题)"}).json()["id"]

    res = client.post(
        "/api/imports/upload",
        headers=admin_h,
        data={"subject_id": str(sid), "source_group": "操作系统单元测试", "auto_publish": "false"},
        files={
            "file": (
                sample_docx.name,
                sample_docx.read_bytes(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["imported_count"] == 27
    assert body["type_summary"] == {"single": 20, "subjective": 7}
