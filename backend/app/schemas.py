"""Pydantic 数据校验模式（Schema）。

知识点：Model（ORM）和 Schema（Pydantic）为什么要分开？
- Model 对应数据库表，包含 password_hash 等敏感字段；
- Schema 负责"接口输入校验"和"接口输出过滤"：
  1. 输入校验：比如用户名长度 3~30、题型枚举限制，不合法 FastAPI 自动返回 422；
  2. 输出过滤：UserOut 里没有 password_hash，从根源上杜绝密码哈希被误发到前端。
"""
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

QuestionType = Literal["single", "multi", "judge", "blank", "subjective"]
QuestionStatus = Literal["draft", "published"]


# ---------------- 认证与用户 ----------------


class RegisterRequest(BaseModel):
    username: str = Field(
        ...,
        min_length=3,
        max_length=30,
        pattern=r"^[a-zA-Z0-9_]+$",
        description="仅支持字母、数字、下划线",
    )
    password: str = Field(..., min_length=6, max_length=64)
    nickname: str = Field(default="", max_length=50)


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=50)
    password: str = Field(..., min_length=1, max_length=64)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    nickname: str
    role: str
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class UserAdminUpdate(BaseModel):
    role: Literal["student", "admin"] | None = None
    is_active: bool | None = None


# ---------------- 题库（科目） ----------------


class SubjectCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: str = Field(default="", max_length=500)
    chapters: list[dict[str, str]] = Field(default_factory=list)


class SubjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    chapters: list[dict[str, str]] | None = None


class SubjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str
    chapters: list[dict[str, Any]]
    created_by: int | None
    created_at: datetime
    published_count: int = 0
    draft_count: int = 0


# ---------------- 题目 ----------------


class QuestionCreate(BaseModel):
    subject_id: int
    chapter: str = Field(default="", max_length=50)
    type: QuestionType
    stem: str = Field(..., min_length=1)
    options: list[str] = Field(default_factory=list)
    answer: Any = None
    explanation: str = ""
    hint: str = ""
    difficulty: int = Field(default=2, ge=1, le=3)
    source_group: str = Field(default="", max_length=100)
    source_badge: str = Field(default="", max_length=150)
    origin: Literal["original", "ai_variant"] = "original"
    status: QuestionStatus = "published"


class QuestionUpdate(BaseModel):
    subject_id: int | None = None
    chapter: str | None = Field(default=None, max_length=50)
    type: QuestionType | None = None
    stem: str | None = Field(default=None, min_length=1)
    options: list[str] | None = None
    answer: Any = None
    explanation: str | None = None
    hint: str | None = None
    difficulty: int | None = Field(default=None, ge=1, le=3)
    source_group: str | None = Field(default=None, max_length=100)
    source_badge: str | None = Field(default=None, max_length=150)
    status: QuestionStatus | None = None


class QuestionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    subject_id: int
    import_job_id: int | None
    chapter: str
    type: str
    stem: str
    options: list[str]
    answer: Any
    explanation: str
    hint: str
    difficulty: int
    source_group: str
    source_badge: str
    origin: str
    status: str
    created_at: datetime


class QuestionPageOut(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[QuestionOut]


class BatchQuestionAction(BaseModel):
    ids: list[int] = Field(default_factory=list)
    import_job_id: int | None = None
    subject_id: int | None = None


# ---------------- 资料导入 ----------------


class TextImportRequest(BaseModel):
    subject_id: int
    source_group: str = Field(default="手动粘贴", max_length=100)
    content: str = Field(..., min_length=1)
    auto_publish: bool = False


class ImportJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    subject_id: int
    subject_name: str = ""
    user_id: int | None
    filename: str
    file_type: str
    method: str
    status: str
    question_count: int
    message: str
    created_at: datetime


class ImportResultOut(BaseModel):
    job: ImportJobOut
    imported_count: int
    type_summary: dict[str, int]
    preview: list[QuestionOut]


# ---------------- 练习、模拟考试与错题本 ----------------


class PracticeQuestionOut(BaseModel):
    """学生作答视图：不包含标准答案与解析，防止前端抓包剧透。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    subject_id: int
    chapter: str
    type: str
    stem: str
    options: list[str]
    hint: str
    difficulty: int
    source_group: str
    source_badge: str
    origin: str
    blank_count: int = 0
    is_favorited: bool = False
    importance_score: float = 0.0
    importance_tier: str = "base"
    importance_label: str = ""
    same_scope_classes: list[str] = Field(default_factory=list)
    other_scope_hits: int = 0


class PracticeListOut(BaseModel):
    total: int
    source_groups: list[str]
    scope_facets: dict[str, list[str]] = Field(default_factory=dict)
    items: list[PracticeQuestionOut]


class PracticeCheckRequest(BaseModel):
    question_id: int
    user_answer: Any = None


class PracticeCheckResponse(BaseModel):
    question_id: int
    is_correct: bool | None
    needs_self_eval: bool
    correct_answer: Any
    explanation: str
    wrong_book_added: bool = False
    wrong_book_stage: int | None = None
    wrong_book_mastered: bool = False


class SelfEvalRequest(BaseModel):
    question_id: int
    is_correct: bool


class ExamStartRequest(BaseModel):
    subject_id: int
    question_count: int = Field(default=20, ge=1, le=100)
    types: list[QuestionType] = Field(default_factory=list)
    duration_minutes: int = Field(default=30, ge=5, le=180)


class ExamSubmitRequest(BaseModel):
    answers: dict[str, Any] = Field(default_factory=dict)
    duration_sec: int = Field(default=0, ge=0)


class ExamQuestionResultOut(BaseModel):
    question: PracticeQuestionOut
    user_answer: Any = None
    is_correct: bool | None = None
    needs_self_eval: bool = False
    correct_answer: Any = None
    explanation: str = ""


class ExamRecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    subject_id: int
    subject_name: str = ""
    question_count: int = 0
    score: float
    total_score: float
    duration_sec: int
    status: str
    created_at: datetime
    submitted_at: datetime | None = None


class ExamDetailOut(ExamRecordOut):
    duration_minutes: int = 30
    correct_count: int = 0
    wrong_count: int = 0
    pending_self_eval_count: int = 0
    questions: list[ExamQuestionResultOut] = Field(default_factory=list)


class WrongBookItemOut(BaseModel):
    id: int
    question_id: int
    subject_id: int
    subject_name: str
    wrong_count: int
    stage: int
    next_review_at: datetime | None
    mastered: bool
    is_due: bool
    question: QuestionOut


class WrongBookSummaryOut(BaseModel):
    total: int
    active_count: int
    due_count: int
    mastered_count: int
    items: list[WrongBookItemOut]


class PseudonymWrongDetailOut(BaseModel):
    """脱敏后的单名用户错题记录（不含真实用户名/昵称，保护隐私）。"""

    code: str  # 如 S002（学生）/ A001（管理员）
    role: str
    wrong_count: int
    stage: int
    mastered: bool


class GlobalWrongQuestionOut(BaseModel):
    question_id: int
    subject_id: int
    subject_name: str
    wrong_user_count: int
    active_user_count: int
    total_wrong_count: int
    question: QuestionOut
    students: list[PseudonymWrongDetailOut]


class GlobalWrongBookOut(BaseModel):
    total_questions: int
    total_wrong_events: int
    affected_users: int
    include_admin: bool
    items: list[GlobalWrongQuestionOut]


# ---------------- AI 网关与出题 ----------------


class AIProbeRequest(BaseModel):
    api_key: str = Field(..., min_length=1)
    base_url: str = ""
    provider_id: str = ""


class AIConfigUpdateRequest(BaseModel):
    mock_mode: bool | None = None
    api_key: str | None = None  # None=保持不变，""=清空
    base_url: str | None = None
    provider_id: str | None = None
    provider_name: str | None = None
    protocol: Literal["openai_compat", "anthropic", "gemini", "mock"] | None = None
    text_model: str | None = None
    vision_model: str | None = None
    supports_json_mode: bool | None = None
    vision_api_key: str | None = None
    vision_base_url: str | None = None
    daily_limit_per_user: int | None = Field(default=None, ge=1, le=500)
    registry_update_url: str | None = None


class AIRegistryUpdateRequest(BaseModel):
    url: str = Field(..., min_length=8)
    allow_untrusted_domains: bool = False


class AIGenerateRequest(BaseModel):
    subject_id: int | None = None
    subject_name: str = Field(default="", max_length=100)
    material_text: str = Field(..., min_length=10, max_length=15000)
    count: int = Field(default=5, ge=1, le=15)
    types: list[QuestionType] = Field(default_factory=list)
    source_group: str = Field(default="AI 变式出题", max_length=100)
    auto_publish: bool = False


class AICallLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int | None
    username: str = ""
    action: str
    provider: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    success: bool
    error: str
    created_at: datetime


# ---------------- 社区 Markdown 资料、众审与比对 ----------------


class MaterialTextCreate(BaseModel):
    subject_id: int | None = None
    subject_name: str = Field(default="", max_length=100)
    title: str = Field(..., min_length=2, max_length=150)
    semester: str = Field(default="2026-2027-1", max_length=30)
    education_level: Literal["本科", "专科", "专升本", "通用"] = "本科"
    major: str = Field(default="通用", max_length=60)
    teacher_name: str = Field(default="", max_length=50)
    class_name: str = Field(default="", max_length=50)
    stage: str = Field(default="期末划重点", max_length=30)
    content_md: str = Field(..., min_length=10)


class MaterialVoteRequest(BaseModel):
    value: Literal[-1, 0, 1]


class MaterialCommentCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=1000)
    parent_id: int | None = None
    tag: Literal["general", "verified", "correction"] = "general"


class MaterialCompareRequest(BaseModel):
    material_ids: list[int] = Field(default_factory=list)
    material_a_id: int | None = None
    material_b_id: int | None = None


class MaterialExtractRequest(BaseModel):
    auto_publish: bool = False


