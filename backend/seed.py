"""演示数据初始化脚本（幂等运行，支持 --reset 重建干净演示数据库）。

用法（在 backend 目录下）：
    .venv\\Scripts\\python seed.py          # 若库中尚无题库，自动填充演示数据
    .venv\\Scripts\\python seed.py --reset  # 重建干净的演示库（适合交作业打包前执行）

内置演示账号：
- 管理员：admin / admin123
- 学生 1：stu01 / 123456（张同学）
- 学生 2：stu02 / 123456（李同学）
- 学生 3：stu03 / 123456（王同学）
"""
from datetime import datetime, timedelta
from pathlib import Path
import sys

from sqlalchemy import select

from app.config import BASE_DIR, settings
from app.database import Base, SessionLocal, engine
from app.models import (
    AnswerRecord,
    ExamRecord,
    Favorite,
    ImportJob,
    MaterialComment,
    MaterialVote,
    Question,
    QuestionMention,
    StudyMaterial,
    Subject,
    User,
    WrongBook,
)
from app.security import hash_password
from app.services.community import compute_content_hash, recompute_review_status
from app.services.parsers import extract_docx_text, parse_questions_from_text

WEB_DEV_QUESTIONS = [
    {
        "type": "single",
        "stem": "在前后端分离的 Web 架构中，浏览器与后端接口最常用的数据交换格式是（ ）。",
        "options": ["A. 二进制可执行文件", "B. JSON", "C. BMP 位图", "D. Word 文档"],
        "answer": "B",
        "hint": "思考 RESTful API 返回的轻量级文本格式。",
        "explanation": "JSON 轻量、易读且原生兼容 JavaScript 与 Python 字典，是前后端分离架构的事实标准。",
        "difficulty": 1,
        "source_group": "Web开发期末精选",
        "source_badge": "Web开发期末精选 · 第1题",
    },
    {
        "type": "single",
        "stem": "RESTful API 规范中，用于“局部更新已有资源”通常使用的 HTTP 方法是（ ）。",
        "options": ["A. GET", "B. DELETE", "C. PATCH", "D. HEAD"],
        "answer": "C",
        "hint": "区分全量替换（PUT）与局部修改（PATCH）。",
        "explanation": "GET 查询、POST 创建、PUT 全量更新、PATCH 局部更新、DELETE 删除。",
        "difficulty": 1,
        "source_group": "Web开发期末精选",
        "source_badge": "Web开发期末精选 · 第2题",
    },
    {
        "type": "single",
        "stem": "开发环境中前端运行在 http://localhost:5173，后端运行在 http://127.0.0.1:8000，直接请求触发浏览器拦截的原因是（ ）。",
        "options": ["A. SQL 注入防护", "B. 浏览器同源策略与 CORS 限制", "C. TCP 三次握手失败", "D. DNS 缓存污染"],
        "answer": "B",
        "hint": "协议、主机、端口三者任一不同即构成跨源。",
        "explanation": "端口 5173 与 8000 不同属于跨源请求，需要后端配置 CORS 响应头或通过 Vite Proxy 同源转发。",
        "difficulty": 2,
        "source_group": "Web开发期末精选",
        "source_badge": "Web开发期末精选 · 第3题",
    },
    {
        "type": "single",
        "stem": "JWT（JSON Web Token）由三部分通过点号拼接而成，其顺序为（ ）。",
        "options": [
            "A. Header.Payload.Signature",
            "B. Payload.Header.Salt",
            "C. Key.Body.Hash",
            "D. Prefix.Token.Footer",
        ],
        "answer": "A",
        "hint": "头部声明算法，载荷存放声明，最后是防篡改签名。",
        "explanation": "JWT 标准格式为 Base64Url(Header).Base64Url(Payload).Signature，服务端通过 SECRET_KEY 验签防篡改。",
        "difficulty": 2,
        "source_group": "Web开发期末精选",
        "source_badge": "Web开发期末精选 · 第4题",
    },
    {
        "type": "multi",
        "stem": "关于用户密码存储与鉴权安全，以下做法正确的有（ ）。",
        "options": [
            "A. 使用 bcrypt 等慢哈希算法并自动加随机盐存储",
            "B. 接口返回的用户对象（Schema）中过滤掉 password_hash 字段",
            "C. 将第三方大模型 API Key 写在前端 Vue 代码中直接调用",
            "D. 在后端路由使用依赖注入（RBAC）校验管理员角色",
        ],
        "answer": ["A", "B", "D"],
        "hint": "API Key 写在前端代码里会被浏览器 F12 直接提取。",
        "explanation": "A、B、D 均符合 Web 安全最佳实践；第三方 API Key 必须通过 BFF 后端代理保管在服务端 .env 中。",
        "difficulty": 2,
        "source_group": "Web开发期末精选",
        "source_badge": "Web开发期末精选 · 第5题",
    },
    {
        "type": "judge",
        "stem": "前端 Vue Router 路由守卫已经拦截了普通学生访问 /admin 页面，因此后端管理接口无需再做权限校验。",
        "options": [],
        "answer": False,
        "hint": "攻击者可以绕过浏览器页面，直接用 curl 或 Postman 请求后端 API。",
        "explanation": "错误。前端路由守卫仅用于优化交互体验，真正的安全底线必须在后端接口通过 Depends(require_admin) 强制校验。",
        "difficulty": 1,
        "source_group": "Web开发期末精选",
        "source_badge": "Web开发期末精选 · 第6题",
    },
    {
        "type": "judge",
        "stem": "使用 ORM（对象关系映射，如 SQLAlchemy）可以用面向对象的方式操作关系型数据库，并有效降低手写拼接 SQL 导致的注入风险。",
        "options": [],
        "answer": True,
        "hint": "ORM 默认采用参数化查询绑定变量。",
        "explanation": "正确。SQLAlchemy 会自动生成参数化 SQL 语句，把数据与指令分离，大幅提升安全性与可维护性。",
        "difficulty": 1,
        "source_group": "Web开发期末精选",
        "source_badge": "Web开发期末精选 · 第7题",
    },
    {
        "type": "blank",
        "stem": "当用户未登录或 JWT 过期时，后端接口通常返回 HTTP 状态码 ______；当已登录但角色权限不足时，应返回 ______。",
        "options": [],
        "answer": [["401", "401 Unauthorized"], ["403", "403 Forbidden"]],
        "hint": "区分“未认证（我是谁）”和“无权限（我能不能做）”。",
        "explanation": "401 Unauthorized 表示未认证或凭证失效；403 Forbidden 表示身份已确认但权限不足。",
        "difficulty": 2,
        "source_group": "Web开发期末精选",
        "source_badge": "Web开发期末精选 · 第8题",
    },
    {
        "type": "single",
        "stem": "使用 v-html 渲染用户输入的 Markdown 内容时，最核心的安全隐患是（ ）。",
        "options": ["A. 内存对齐错误", "B. XSS 跨站脚本攻击", "C. 磁盘碎片过多", "D. 死锁"],
        "answer": "B",
        "hint": "若未转义 <script> 或事件属性，恶意脚本会在其他用户浏览器中执行。",
        "explanation": "渲染前必须先对 < > & \" ' 进行 HTML 实体转义，杜绝 XSS 跨站脚本攻击。",
        "difficulty": 2,
        "source_group": "Web开发期末精选",
        "source_badge": "Web开发期末精选 · 第9题",
    },
    {
        "type": "subjective",
        "stem": "简述前后端分离架构相比传统服务端模板渲染（如 JSP）的主要优势。",
        "options": [],
        "answer": "1. 职责解耦：前端专注界面交互，后端专注业务逻辑与数据接口，可并行开发；2. 多端复用：同一套 RESTful API 可同时服务 Web、小程序与 App；3. 体验流畅：SPA 局部刷新减少整页重载开销；4. 易于测试与独立部署扩展。",
        "hint": "从开发分工、接口复用、用户体验和部署维护四个维度回答。",
        "explanation": "答出解耦、多端复用、局部刷新体验与易维护四个采分点即可拿满。",
        "difficulty": 2,
        "source_group": "Web开发期末精选",
        "source_badge": "Web开发期末精选 · 第10题",
    },
]

FALLBACK_OS_QUESTIONS = [
    {
        "type": "single",
        "stem": "一个进程的读磁盘操作完成后，操作系统针对该进程必做的是_________。",
        "options": ["A. 降低进程优先级", "B. 修改进程状态为就绪态", "C. 增加进程时间片大小", "D. 给进程分配用户内存空间"],
        "answer": "B",
        "explanation": "I/O 完成后设备发出中断，操作系统唤醒该进程，将其由阻塞态改为就绪态。",
        "source_group": "操作系统单元测试",
        "source_badge": "操作系统单元测试 · 第1题",
    },
    {
        "type": "single",
        "stem": "下面关于并发性的论述中正确的是______。",
        "options": [
            "A. 并发性是指若干事件在同一时间间隔发生",
            "B. 并发性是指若干事件在同一时刻发生",
            "C. 并发性是指若干事件在不同时间间隔发生",
            "D. 并发性是指若干事件在不同时刻发生",
        ],
        "answer": "A",
        "explanation": "并发是宏观上同一时间间隔内同时发生、微观上交替执行；同一时刻发生称为并行。",
        "source_group": "操作系统单元测试",
        "source_badge": "操作系统单元测试 · 第2题",
    },
    {
        "type": "single",
        "stem": "在预防死锁时，若规定一个进程请求新资源之前首先释放已经占有的资源，则是破坏了死锁的______条件。",
        "options": ["A. 不可剥夺", "B. 循环等待", "C. 请求和保持", "D. 互斥条件"],
        "answer": "C",
        "explanation": "请求新资源前先释放已占有资源，破坏的是请求和保持条件。",
        "source_group": "操作系统单元测试",
        "source_badge": "操作系统单元测试 · 第3题",
    },
    {
        "type": "single",
        "stem": "文件系统的主要目的是_______。",
        "options": ["A. 用于存贮系统文档", "B. 提高外围设备的输入输出速度", "C. 实现对文件的按名存取", "D. 实现虚拟存贮器"],
        "answer": "C",
        "explanation": "文件系统通过目录将文件名映射到物理位置，核心目的是按名存取。",
        "source_group": "操作系统单元测试",
        "source_badge": "操作系统单元测试 · 第4题",
    },
    {
        "type": "single",
        "stem": "某系统中共有 11 台磁带机，X 个进程共享此磁带机，每个进程最多请求使用 3 台，则系统必然不会死锁的最大 X 值是_________。",
        "options": ["A. 7", "B. 5", "C. 6", "D. 4"],
        "answer": "B",
        "explanation": "满足 2X + 1 <= 11，即 X <= 5 时必然不会发生死锁。",
        "source_group": "操作系统单元测试",
        "source_badge": "操作系统单元测试 · 第5题",
    },
    {
        "type": "judge",
        "stem": "用户级线程的切换无需陷入操作系统内核态，因此比内核级线程切换效率更高。",
        "options": [],
        "answer": True,
        "explanation": "正确。用户级线程由用户空间线程库调度管理，无需模式切换。",
        "source_group": "操作系统单元测试",
        "source_badge": "操作系统单元测试 · 第6题",
    },
]


def _get_or_create_user(db, username: str, password: str, nickname: str, role: str) -> User:
    u = db.scalar(select(User).where(User.username == username))
    if u is None:
        u = User(username=username, password_hash=hash_password(password), nickname=nickname, role=role)
        db.add(u)
        db.flush()
    return u


def _resolve_sqlite_path() -> Path:
    url = settings.database_url
    if url.startswith("sqlite:///"):
        raw = url[len("sqlite:///") :]
        p = Path(raw)
        if not p.is_absolute():
            p = BASE_DIR / p
        return p
    return BASE_DIR / "data" / "examrush.db"


def seed(reset: bool = False) -> None:
    db_path = _resolve_sqlite_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if reset and db_path.exists():
        engine.dispose()
        db_path.unlink()
        print(f"[seed] 已清理旧数据库：{db_path}")

    Base.metadata.create_all(bind=engine)

    with SessionLocal() as db:
        admin = _get_or_create_user(db, settings.admin_username, settings.admin_password, "系统管理员", "admin")
        stu1 = _get_or_create_user(db, "stu01", "123456", "张同学", "student")
        stu2 = _get_or_create_user(db, "stu02", "123456", "李同学", "student")
        stu3 = _get_or_create_user(db, "stu03", "123456", "王同学", "student")

        # 若已有题库且不是 reset，直接跳过保持幂等
        if db.scalar(select(Subject.id).limit(1)) is not None:
            db.commit()
            print("[seed] 数据库已有题库数据，跳过重复初始化（如需重置请运行 python seed.py --reset）。")
            return

        # 1. 创建两门核心演示科目
        os_subj = Subject(
            name="计算机操作系统",
            description="2026-2027 第一学期期末冲刺题库（含单元测试真题、表格计算题与多班划重点）",
            created_by=admin.id,
        )
        web_subj = Subject(
            name="Web 应用系统开发",
            description="《Web 应用系统开发》课程核心知识点精选（Vue 3 / FastAPI / REST / JWT / 安全与数据库）",
            created_by=admin.id,
        )
        db.add_all([os_subj, web_subj])
        db.flush()

        # 2. 导入《计算机操作系统》题目（优先读取工作区真实 docx，否则用内置精选集）
        os_questions: list[Question] = []
        sample_docx = BASE_DIR.parent.parent / "网页示例" / "操作系统单元测试复习整理.docx"
        if sample_docx.exists():
            raw_text = extract_docx_text(sample_docx.read_bytes())
            parsed = parse_questions_from_text(raw_text, source_group="操作系统单元测试")
            job = ImportJob(
                subject_id=os_subj.id,
                user_id=admin.id,
                filename=sample_docx.name,
                file_type="docx",
                method="rule",
                status="done",
                question_count=len(parsed),
                message=f"初始化演示数据：规则引擎解析 {len(parsed)} 题",
            )
            db.add(job)
            db.flush()
            for pq in parsed:
                q = Question(
                    subject_id=os_subj.id,
                    import_job_id=job.id,
                    chapter=pq.chapter,
                    type=pq.type,
                    stem=pq.stem,
                    options=pq.options,
                    answer=pq.answer,
                    explanation=pq.explanation,
                    hint=pq.hint,
                    source_group=pq.source_group,
                    source_badge=pq.source_badge,
                    origin="original",
                    status="published",
                )
                db.add(q)
                os_questions.append(q)
        else:
            for item in FALLBACK_OS_QUESTIONS:
                q = Question(subject_id=os_subj.id, status="published", origin="original", **item)
                db.add(q)
                os_questions.append(q)

        # 3. 导入《Web 应用系统开发》题目
        web_questions: list[Question] = []
        for item in WEB_DEV_QUESTIONS:
            q = Question(subject_id=web_subj.id, status="published", origin="original", **item)
            db.add(q)
            web_questions.append(q)

        db.flush()

        # 4. 生成 4 份多班/跨层次社区 Markdown 资料 + 点赞评论 + 考纲域提及频次
        def _fmt_q(idx: int, q: Question) -> str:
            lines = [f"{idx}. {q.stem}"]
            lines.extend(q.options or [])
            lines.append(f"【答案】{q.answer}")
            if q.explanation:
                lines.append(f"【解析】{q.explanation}")
            return "\n".join(lines)

        pick = lambda indices: "一、单选题\n" + "\n\n".join(
            _fmt_q(i + 1, os_questions[idx]) for i, idx in enumerate(indices) if idx < len(os_questions)
        )

        # 计科1/2/3班（本科同卷域）共同划到 Q0/Q1/Q6；Q2/Q3 两班重合；专科计应1班也划到 Q0/Q1 及自身特色题
        mats_spec = [
            ("操作系统期末划重点（计科1班整理）", "本科", "计算机科学与技术", "张忱", "计科1班", stu1, [0, 1, 2, 3, 6]),
            ("操作系统期末划重点（计科2班整理）", "本科", "计算机科学与技术", "张忱", "计科2班", stu2, [0, 1, 2, 4, 6]),
            ("操作系统考前必看（计科3班整理）", "本科", "计算机科学与技术", "张忱", "计科3班", stu3, [0, 1, 5, 6]),
            ("操作系统复习范围（专科计应1班）", "专科", "计算机应用技术", "张忱", "计应1班", stu2, [0, 1, 8 if len(os_questions) > 8 else 4]),
        ]

        created_mats: list[StudyMaterial] = []
        for title, level, major, teacher, cls, uploader, q_indices in mats_spec:
            md_body = pick(q_indices)
            mat = StudyMaterial(
                subject_id=os_subj.id,
                uploader_id=uploader.id,
                semester="2026-2027-1",
                education_level=level,
                major=major,
                teacher_name=teacher,
                class_name=cls,
                stage="期末划重点",
                title=title,
                source_format="md",
                content_md=md_body,
                content_hash=compute_content_hash(md_body),
                confirmations=[],
                upvotes=0,
                downvotes=0,
                review_status="reviewing",
            )
            db.add(mat)
            db.flush()
            created_mats.append(mat)

            # 写入题目考纲域提及频次（驱动「🔥 高频优先」与 ECharts 高频雷达）
            for idx in q_indices:
                if idx < len(os_questions):
                    db.add(
                        QuestionMention(
                            question_id=os_questions[idx].id,
                            material_id=mat.id,
                            semester="2026-2027-1",
                            education_level=level,
                            major=major,
                            teacher_name=teacher,
                            class_name=cls,
                            stage="期末划重点",
                        )
                    )

        # 给第 1 份资料投 3 个赞晋升「✨ 社区精选」，并添加一条已核对评论与楼中楼回复
        for voter in (stu1, stu2, stu3):
            db.add(MaterialVote(material_id=created_mats[0].id, user_id=voter.id, value=1))
        created_mats[0].upvotes = 3
        recompute_review_status(created_mats[0])

        root_c = MaterialComment(
            material_id=created_mats[0].id,
            user_id=stu2.id,
            tag="verified",
            content="和我们计科2班张老师课堂划的重点高度一致，答案已逐题核对教材无误！",
        )
        db.add(root_c)
        db.flush()
        db.add(
            MaterialComment(
                material_id=created_mats[0].id,
                user_id=stu1.id,
                parent_id=root_c.id,
                tag="general",
                content="太好了！可以用右上角「多班资料重合比对」一键看三个班共同划到的必考点。",
            )
        )

        # 5. 生成近 5 天的演示刷题记录、模拟考试成绩与多学生错题本（让图表与全站错题库开箱即亮）
        now = datetime.now()
        demo_answers = [
            (stu1, os_questions[0], "B", True, 4),
            (stu1, os_questions[1], "B", False, 4),
            (stu1, os_questions[2], "A", False, 3),
            (stu1, os_questions[3], "C", True, 2),
            (stu1, web_questions[0], "B", True, 2),
            (stu1, web_questions[2], "B", True, 1),
            (stu1, web_questions[4], ["A", "B", "D"], True, 1),
            (stu1, web_questions[5], False, True, 0),
            (stu2, os_questions[1], "B", False, 2),
            (stu2, os_questions[2], "A", False, 1),
            (stu3, os_questions[1], "D", False, 1),
        ]
        for u, q, ans, ok, days_ago in demo_answers:
            db.add(
                AnswerRecord(
                    user_id=u.id,
                    question_id=q.id,
                    exam_id=None,
                    user_answer=ans,
                    is_correct=ok,
                    created_at=now - timedelta(days=days_ago),
                )
            )

        # 错题本（跨 3 位学生，展示管理员全站总错题库的脱敏伪号 S002/S003/S004）
        db.add_all(
            [
                WrongBook(user_id=stu1.id, question_id=os_questions[1].id, wrong_count=2, stage=0, next_review_at=now - timedelta(hours=2), mastered=False),
                WrongBook(user_id=stu1.id, question_id=os_questions[2].id, wrong_count=1, stage=1, next_review_at=now + timedelta(days=2), mastered=False),
                WrongBook(user_id=stu2.id, question_id=os_questions[1].id, wrong_count=3, stage=0, next_review_at=now - timedelta(hours=1), mastered=False),
                WrongBook(user_id=stu2.id, question_id=os_questions[2].id, wrong_count=1, stage=0, next_review_at=now + timedelta(days=1), mastered=False),
                WrongBook(user_id=stu3.id, question_id=os_questions[1].id, wrong_count=1, stage=2, next_review_at=now + timedelta(days=4), mastered=False),
            ]
        )

        # 收藏夹
        db.add(Favorite(user_id=stu1.id, question_id=os_questions[0].id))
        db.add(Favorite(user_id=stu1.id, question_id=web_questions[4].id))

        # 2 场已交卷模拟考试（给 ECharts 成绩曲线展示进步趋势）
        for idx, (subj, qs, score, days_ago) in enumerate(
            [
                (os_subj, os_questions[:5], 70.0, 3),
                (web_subj, web_questions[:5], 90.0, 1),
            ],
            start=1,
        ):
            db.add(
                ExamRecord(
                    user_id=stu1.id,
                    subject_id=subj.id,
                    question_ids=[q.id for q in qs],
                    score=score,
                    total_score=100.0,
                    duration_sec=240 + idx * 45,
                    status="submitted",
                    created_at=now - timedelta(days=days_ago),
                    submitted_at=now - timedelta(days=days_ago),
                )
            )

        db.commit()
        print(
            f"[seed] 初始化完成！账号 4 个，科目 2 个（操作系统 {len(os_questions)} 题 + Web开发 {len(web_questions)} 题），"
            f"社区多班资料 {len(created_mats)} 份。"
        )


if __name__ == "__main__":
    seed(reset="--reset" in sys.argv)
