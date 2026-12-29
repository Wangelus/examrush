"""数据模型：一个类 = 一张表，一个属性 = 一列。

对应技术方案中的 ER 图，共 9 张表。
字段设计对齐了 personalized-study-guide-builder Skill 的 QUESTIONS 结构，
方便以后"Skill 生成的 HTML ⇄ 数据库题库"双向转换。
"""
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


class TimestampMixin:
    """混入类：给表统一加上创建时间。"""

    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class User(TimestampMixin, Base):
    __tablename__ = "user"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(128))  # 只存哈希，绝不存明文密码
    nickname: Mapped[str] = mapped_column(String(50), default="")
    role: Mapped[str] = mapped_column(String(20), default="student")  # student / admin
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Subject(TimestampMixin, Base):
    """题库（科目），如"计算机操作系统"。"""

    __tablename__ = "subject"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    description: Mapped[str] = mapped_column(Text, default="")
    # 章节列表，如 [{"id": "ch1", "name": "操作系统引论"}]
    chapters: Mapped[list] = mapped_column(JSON, default=list)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("user.id", ondelete="SET NULL"))

    questions: Mapped[list["Question"]] = relationship(back_populates="subject", cascade="all, delete-orphan")


class ImportJob(TimestampMixin, Base):
    """一次资料导入任务（上传一个文件 = 一条记录）。"""

    __tablename__ = "import_job"

    id: Mapped[int] = mapped_column(primary_key=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subject.id", ondelete="CASCADE"))
    user_id: Mapped[int | None] = mapped_column(ForeignKey("user.id", ondelete="SET NULL"))
    filename: Mapped[str] = mapped_column(String(255))
    file_type: Mapped[str] = mapped_column(String(20))  # md / docx / pdf / image / html / text
    method: Mapped[str] = mapped_column(String(20), default="rule")  # rule / ai_text / ai_vision / skill_html
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending / done / failed
    question_count: Mapped[int] = mapped_column(Integer, default=0)
    message: Mapped[str] = mapped_column(Text, default="")  # 失败原因或解析摘要


class Question(TimestampMixin, Base):
    __tablename__ = "question"

    id: Mapped[int] = mapped_column(primary_key=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subject.id", ondelete="CASCADE"), index=True)
    import_job_id: Mapped[int | None] = mapped_column(ForeignKey("import_job.id", ondelete="SET NULL"))
    chapter: Mapped[str] = mapped_column(String(50), default="")
    # single 单选 / multi 多选 / judge 判断 / blank 填空 / subjective 简答计算
    type: Mapped[str] = mapped_column(String(20), index=True)
    stem: Mapped[str] = mapped_column(Text)  # 题干
    options: Mapped[list] = mapped_column(JSON, default=list)  # ["A. ...", "B. ..."]
    # 统一用 JSON：单选 "B"、多选 ["A","C"]、判断 true、填空 [["答案1","等价写法"], ["第二空"]]
    answer: Mapped[object] = mapped_column(JSON, nullable=True)
    explanation: Mapped[str] = mapped_column(Text, default="")  # 解析
    hint: Mapped[str] = mapped_column(Text, default="")  # 思路点拨（不剧透）
    difficulty: Mapped[int] = mapped_column(Integer, default=2)  # 1 易 2 中 3 难
    source_group: Mapped[str] = mapped_column(String(100), default="")  # 如 "单元测试"
    source_badge: Mapped[str] = mapped_column(String(150), default="")  # 如 "单元测试 · 第12题"
    origin: Mapped[str] = mapped_column(String(20), default="original")  # original / ai_variant
    status: Mapped[str] = mapped_column(String(20), default="published", index=True)  # draft / published

    subject: Mapped[Subject] = relationship(back_populates="questions")


class ExamRecord(TimestampMixin, Base):
    """一次模拟考试。"""

    __tablename__ = "exam_record"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), index=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subject.id", ondelete="CASCADE"))
    question_ids: Mapped[list] = mapped_column(JSON, default=list)  # 本次试卷抽到的题
    score: Mapped[float] = mapped_column(Float, default=0)
    total_score: Mapped[float] = mapped_column(Float, default=100)
    duration_sec: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default="ongoing")  # ongoing / submitted
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime)


class AnswerRecord(TimestampMixin, Base):
    """每做一道题留一条记录（练习时 exam_id 为空）。"""

    __tablename__ = "answer_record"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), index=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("question.id", ondelete="CASCADE"), index=True)
    exam_id: Mapped[int | None] = mapped_column(ForeignKey("exam_record.id", ondelete="CASCADE"))
    user_answer: Mapped[object] = mapped_column(JSON, nullable=True)
    is_correct: Mapped[bool | None] = mapped_column(Boolean)  # 主观题自评前为空


class WrongBook(TimestampMixin, Base):
    """错题本 + 间隔复习状态。"""

    __tablename__ = "wrong_book"
    __table_args__ = (UniqueConstraint("user_id", "question_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), index=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("question.id", ondelete="CASCADE"))
    wrong_count: Mapped[int] = mapped_column(Integer, default=1)
    stage: Mapped[int] = mapped_column(Integer, default=0)  # 复习阶段 0~5，对应 1/2/4/7/15 天
    next_review_at: Mapped[datetime | None] = mapped_column(DateTime)
    mastered: Mapped[bool] = mapped_column(Boolean, default=False)


class Favorite(TimestampMixin, Base):
    __tablename__ = "favorite"
    __table_args__ = (UniqueConstraint("user_id", "question_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), index=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("question.id", ondelete="CASCADE"))


class AICallLog(TimestampMixin, Base):
    """AI 调用审计日志：谁、何时、调了什么、花了多少 token。"""

    __tablename__ = "ai_call_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("user.id", ondelete="SET NULL"), index=True)
    action: Mapped[str] = mapped_column(String(30))  # generate / extract / vision / probe
    provider: Mapped[str] = mapped_column(String(50), default="")
    model: Mapped[str] = mapped_column(String(100), default="")
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    success: Mapped[bool] = mapped_column(Boolean, default=True)
    error: Mapped[str] = mapped_column(Text, default="")


class StudyMaterial(TimestampMixin, Base):
    """社区共享复习资料（统一转存为 Markdown，按考纲域归档 + SHA-256 防冗余去重）。"""

    __tablename__ = "study_material"

    id: Mapped[int] = mapped_column(primary_key=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subject.id", ondelete="CASCADE"), index=True)
    uploader_id: Mapped[int | None] = mapped_column(ForeignKey("user.id", ondelete="SET NULL"), index=True)

    # 5 维考纲与来源元数据（解决同老师教本科/专科或不同专业导致试卷不同的问题）
    semester: Mapped[str] = mapped_column(String(30), default="2026-2027-1", index=True)
    education_level: Mapped[str] = mapped_column(String(20), default="本科", index=True)  # 本科 / 专科 / 专升本
    major: Mapped[str] = mapped_column(String(60), default="通用", index=True)
    teacher_name: Mapped[str] = mapped_column(String(50), default="", index=True)
    class_name: Mapped[str] = mapped_column(String(50), default="")
    stage: Mapped[str] = mapped_column(String(30), default="期末划重点")

    title: Mapped[str] = mapped_column(String(150))
    source_format: Mapped[str] = mapped_column(String(20), default="md")  # docx / md / txt / pdf / text
    content_md: Mapped[str] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String(64), index=True)  # SHA-256 标准化指纹

    # 去重合并后的跨班/多同学印证记录列表
    confirmations: Mapped[list] = mapped_column(JSON, default=list)

    # 社区众审字段
    upvotes: Mapped[int] = mapped_column(Integer, default=0)
    downvotes: Mapped[int] = mapped_column(Integer, default=0)
    review_status: Mapped[str] = mapped_column(String(20), default="reviewing", index=True)  # reviewing / verified / folded
    extracted_job_id: Mapped[int | None] = mapped_column(ForeignKey("import_job.id", ondelete="SET NULL"))


class MaterialVote(TimestampMixin, Base):
    """社区资料点赞/点踩记录（每人每篇仅一票，防刷票）。"""

    __tablename__ = "material_vote"
    __table_args__ = (UniqueConstraint("material_id", "user_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("study_material.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), index=True)
    value: Mapped[int] = mapped_column(Integer)  # +1 赞 / -1 踩


class MaterialComment(TimestampMixin, Base):
    """社区资料评论与楼中楼回复（支持标注审核意见：普通讨论 / 已核对 / 纠错建议）。"""

    __tablename__ = "material_comment"

    id: Mapped[int] = mapped_column(primary_key=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("study_material.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("user.id", ondelete="SET NULL"))
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("material_comment.id", ondelete="CASCADE"))
    tag: Mapped[str] = mapped_column(String(20), default="general")  # general / verified / correction
    content: Mapped[str] = mapped_column(Text)


class QuestionMention(TimestampMixin, Base):
    """题目跨班/跨资料提及频次关联表（零题干冗余，支撑分考纲域高频重要度计算）。"""

    __tablename__ = "question_mention"

    id: Mapped[int] = mapped_column(primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("question.id", ondelete="CASCADE"), index=True)
    material_id: Mapped[int | None] = mapped_column(ForeignKey("study_material.id", ondelete="SET NULL"), index=True)
    semester: Mapped[str] = mapped_column(String(30), default="2026-2027-1", index=True)
    education_level: Mapped[str] = mapped_column(String(20), default="本科", index=True)
    major: Mapped[str] = mapped_column(String(60), default="通用", index=True)
    teacher_name: Mapped[str] = mapped_column(String(50), default="", index=True)
    class_name: Mapped[str] = mapped_column(String(50), default="")
    stage: Mapped[str] = mapped_column(String(30), default="期末划重点")
