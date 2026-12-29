"""AI 网关配置（BYOK 个人自备密钥 / 学生自费 Token 模式）、多厂商自动识别、注册表安全更新、变式出题与视觉识题路由（/api/ai）。"""
from collections import Counter
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
import pymupdf
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import AICallLog, ImportJob, Question, Subject, User
from ..schemas import (
    AICallLogOut,
    AIConfigUpdateRequest,
    AIGenerateRequest,
    AIProbeRequest,
    AIRegistryUpdateRequest,
    ImportJobOut,
    ImportResultOut,
    QuestionOut,
)
from ..security import get_current_user, require_admin
from ..services.ai import (
    ImageInput,
    extract_questions_from_images_via_ai,
    fetch_and_update_registry,
    generate_questions_via_ai,
    get_ai_status,
    load_ai_config,
    load_registry,
    probe_provider,
    refresh_models_for_config,
    rollback_registry,
    save_ai_config,
)

router = APIRouter(prefix="/api/ai", tags=["AI 智能网关"])

IMAGE_MIMES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}
MAX_VISION_FILE_BYTES = 15 * 1024 * 1024
MAX_PDF_VISION_PAGES = 5


def _resolve_or_create_subject(
    db: Session,
    user: User,
    subject_id: int | None,
    subject_name: str = "",
) -> Subject:
    """按已有 subject_id 查找，或根据用户输入的自定义科目名称自动复用/新建科目。"""
    if subject_id is not None:
        subj = db.get(Subject, subject_id)
        if subj is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="目标科目不存在")
        return subj

    clean_name = subject_name.strip()
    if not clean_name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="请选择已有科目或输入新科目名称")
    if len(clean_name) > 100:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="科目名称不能超过 100 个字符")

    existing = db.scalar(select(Subject).where(func.lower(Subject.name) == clean_name.lower()))
    if existing is not None:
        return existing

    new_subj = Subject(
        name=clean_name,
        description=f"由 {user.nickname or user.username} 使用 AI 刷题助手时自动创建",
        created_by=user.id,
    )
    db.add(new_subj)
    db.flush()
    return new_subj


@router.get("/status")
def ai_status(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """获取当前登录用户自己的 BYOK AI 网关状态（仅返回个人掩码 Key、能力徽章、模型与剩余配额）。"""
    return get_ai_status(db, current_user.id, is_admin=current_user.role == "admin")


@router.post("/config/probe")
def probe_ai_key(payload: AIProbeRequest, _: User = Depends(get_current_user)):
    """用户粘贴个人 API Key 后调用只读 /models 接口自动识别厂商并拉取最新模型列表。"""
    res = probe_provider(payload.api_key, base_url=payload.base_url, provider_id=payload.provider_id)
    return {
        "ok": res.ok,
        "provider_id": res.provider_id,
        "provider_name": res.provider_name,
        "protocol": res.protocol,
        "base_url": res.base_url,
        "models": [
            {"id": m.id, "supports_vision": m.supports_vision, "input_modalities": m.input_modalities}
            for m in res.models
        ],
        "recommended_text_model": res.recommended_text_model,
        "recommended_vision_model": res.recommended_vision_model,
        "supports_text": res.supports_text,
        "supports_vision": res.supports_vision,
        "supports_json_mode": res.supports_json_mode,
        "message": res.message,
    }


@router.put("/config")
def update_ai_config(
    payload: AIConfigUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """保存当前用户自己的 BYOK AI 网关配置（严格按用户 ID 独立存储，学生自费 Token，绝不串用或返回明文）。"""
    is_admin = current_user.role == "admin"
    cfg = load_ai_config(user_id=current_user.id, allow_env_fallback=is_admin)
    updates = payload.model_dump(exclude_unset=True)

    # 非管理员不可修改全局注册表更新地址
    if not is_admin:
        updates.pop("registry_update_url", None)

    for field_name, val in updates.items():
        if val is None:
            continue
        setattr(cfg, field_name, val)

    # 若更换了 Key 但未指定模型，或主动开启 mock，尝试刷新模型缓存
    if "api_key" in updates and cfg.api_key and not cfg.mock_mode:
        probe = probe_provider(cfg.api_key, base_url=cfg.base_url, provider_id=cfg.provider_id)
        if probe.ok:
            cfg.provider_id = probe.provider_id
            cfg.provider_name = probe.provider_name
            cfg.protocol = probe.protocol
            cfg.base_url = probe.base_url
            cfg.supports_json_mode = probe.supports_json_mode
            cfg.cached_models = [
                {"id": m.id, "supports_vision": m.supports_vision, "input_modalities": m.input_modalities}
                for m in probe.models
            ]
            if not cfg.text_model:
                cfg.text_model = probe.recommended_text_model
            if not cfg.vision_model:
                cfg.vision_model = probe.recommended_vision_model
            cfg.supports_vision = bool(cfg.vision_model)

    if cfg.mock_mode:
        cfg = refresh_models_for_config(cfg, force=True, user_id=current_user.id)

    save_ai_config(cfg, user_id=current_user.id)
    return get_ai_status(db, current_user.id, is_admin=is_admin)


@router.post("/models/refresh")
def refresh_ai_models(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """强制向厂商 /models 接口重新拉取当前用户 Key 的最新可用模型列表。"""
    is_admin = current_user.role == "admin"
    cfg = load_ai_config(user_id=current_user.id, allow_env_fallback=is_admin)
    if not cfg.mock_mode and not cfg.api_key:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="请先配置个人 API Key 或开启 Mock 模式")
    cfg = refresh_models_for_config(cfg, force=True, user_id=current_user.id)
    save_ai_config(cfg, user_id=current_user.id)
    return get_ai_status(db, current_user.id, is_admin=is_admin)


@router.get("/registry")
def get_provider_registry(_: User = Depends(get_current_user)):
    """查看当前生效的厂商注册表（版本与支持厂商列表）。"""
    return load_registry().model_dump()


@router.post("/registry/update")
def update_provider_registry(payload: AIRegistryUpdateRequest, _: User = Depends(require_admin)):
    """从远程 HTTPS 地址更新全局厂商注册表（仅管理员可操作，内置白名单与结构校验）。"""
    try:
        return fetch_and_update_registry(payload.url, allow_untrusted_domains=payload.allow_untrusted_domains)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/registry/rollback")
def rollback_provider_registry(_: User = Depends(require_admin)):
    """一键回滚全局厂商注册表到上一版本或内置默认版（仅管理员可操作）。"""
    return rollback_registry()


@router.get("/logs", response_model=list[AICallLogOut])
def list_ai_logs(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """查看最近 50 条 AI 调用审计日志（普通学生仅见本人自费账单，管理员可见全站审计日志）。"""
    stmt = (
        select(AICallLog, User.username)
        .outerjoin(User, User.id == AICallLog.user_id)
        .order_by(AICallLog.id.desc())
        .limit(50)
    )
    if current_user.role != "admin":
        stmt = stmt.where(AICallLog.user_id == current_user.id)
    rows = db.execute(stmt).all()
    out: list[AICallLogOut] = []
    for log, uname in rows:
        item = AICallLogOut.model_validate(log)
        item.username = uname or "系统"
        out.append(item)
    return out


def _persist_ai_drafts(
    db: Session,
    subject: Subject,
    admin: User,
    filename: str,
    file_type: str,
    method: str,
    source_group: str,
    auto_publish: bool,
    drafts: list,
    meta: dict,
    origin: str,
) -> ImportResultOut:
    dropped = meta.get("dropped_invalid", 0)
    msg = (
        f"模型 {meta.get('model', '')} 生成 {len(drafts)} 题"
        f"（Token: {meta.get('prompt_tokens', 0)}+{meta.get('completion_tokens', 0)}"
        + (f"，已自动过滤 {dropped} 条畸形输出" if dropped else "")
        + "）"
    )
    job = ImportJob(
        subject_id=subject.id,
        user_id=admin.id,
        filename=filename,
        file_type=file_type,
        method=method,
        status="done" if drafts else "failed",
        question_count=len(drafts),
        message=msg,
    )
    db.add(job)
    db.flush()

    status_val = "published" if auto_publish else "draft"
    created: list[Question] = []
    for idx, d in enumerate(drafts, start=1):
        badge = f"{source_group} · 第{idx}题" if source_group else f"AI 生成 · 第{idx}题"
        q = Question(
            subject_id=subject.id,
            import_job_id=job.id,
            type=d.type,
            stem=d.stem,
            options=d.options,
            answer=d.answer,
            explanation=d.explanation,
            hint=d.hint,
            difficulty=d.difficulty,
            source_group=source_group,
            source_badge=badge,
            origin=origin,
            status=status_val,
        )
        db.add(q)
        created.append(q)

    db.commit()
    db.refresh(job)
    for q in created[:15]:
        db.refresh(q)

    job_out = ImportJobOut.model_validate(job)
    job_out.subject_name = subject.name
    return ImportResultOut(
        job=job_out,
        imported_count=len(created),
        type_summary=dict(Counter(q.type for q in created)),
        preview=[QuestionOut.model_validate(q) for q in created[:15]],
    )


@router.post("/generate", response_model=ImportResultOut)
def ai_generate_questions(
    payload: AIGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """使用当前用户自备 API Key（BYOK）根据粘贴的教材笔记生成结构化变式题（学生产出强制存草稿，并可即时自测/导出）。"""
    subject = _resolve_or_create_subject(db, current_user, payload.subject_id, payload.subject_name)
    is_admin = current_user.role == "admin"

    try:
        drafts, meta = generate_questions_via_ai(
            db=db,
            user_id=current_user.id,
            material_text=payload.material_text,
            count=payload.count,
            types=list(payload.types),
            is_admin=is_admin,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return _persist_ai_drafts(
        db=db,
        subject=subject,
        admin=current_user,
        filename=f"{payload.source_group or 'AI出题'}.txt",
        file_type="text",
        method="ai_text",
        source_group=payload.source_group.strip() or "AI 变式出题",
        auto_publish=payload.auto_publish and is_admin,
        drafts=drafts,
        meta=meta,
        origin="ai_variant",
    )


@router.post("/vision-import", response_model=ImportResultOut)
async def ai_vision_import(
    subject_id: int | None = Form(default=None),
    subject_name: str = Form(default=""),
    source_group: str = Form(default=""),
    extra_note: str = Form(default=""),
    page_start: int = Form(default=1),
    page_end: int = Form(default=2),
    auto_publish: bool = Form(default=False),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """使用当前用户自备 API Key 上传题目图片或扫描版 PDF 进行 AI 视觉识题（学生产出强制存草稿，支持即时导出）。"""
    subject = _resolve_or_create_subject(db, current_user, subject_id, subject_name)
    is_admin = current_user.role == "admin"

    filename = file.filename or "image.jpg"
    ext = Path(filename).suffix.lower()
    if ext not in IMAGE_MIMES and ext != ".pdf":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="视觉识题仅支持 .jpg / .png / .webp 图片或 .pdf 扫描件",
        )

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="上传文件为空")
    if len(raw_bytes) > MAX_VISION_FILE_BYTES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="单文件不能超过 15MB")

    images: list[ImageInput] = []
    if ext == ".pdf":
        doc = pymupdf.open(stream=raw_bytes, filetype="pdf")
        try:
            total = len(doc)
            start = max(1, page_start)
            end = min(total, max(start, page_end), start + MAX_PDF_VISION_PAGES - 1)
            for pno in range(start - 1, end):
                pix = doc[pno].get_pixmap(dpi=144)
                images.append(
                    ImageInput(
                        data_bytes=pix.tobytes("png"),
                        mime_type="image/png",
                        filename=f"{Path(filename).stem}_p{pno + 1}.png",
                    )
                )
        finally:
            doc.close()
    else:
        images.append(ImageInput(data_bytes=raw_bytes, mime_type=IMAGE_MIMES[ext], filename=filename))

    try:
        drafts, meta = extract_questions_from_images_via_ai(
            db=db,
            user_id=current_user.id,
            images=images,
            extra_note=extra_note,
            is_admin=is_admin,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    group_name = source_group.strip() or Path(filename).stem
    return _persist_ai_drafts(
        db=db,
        subject=subject,
        admin=current_user,
        filename=filename,
        file_type="pdf" if ext == ".pdf" else "image",
        method="ai_vision",
        source_group=group_name,
        auto_publish=auto_publish and is_admin,
        drafts=drafts,
        meta=meta,
        origin="original",
    )
