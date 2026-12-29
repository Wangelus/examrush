"""AI 网关配置、多厂商自动识别、注册表安全更新、变式出题与视觉识题路由（/api/ai）。"""
from collections import Counter
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
import pymupdf
from sqlalchemy import select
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


@router.get("/status")
def ai_status(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """获取 AI 网关当前状态（仅返回掩码 Key、能力徽章、当前模型与剩余配额）。"""
    return get_ai_status(db, current_user.id)


@router.post("/config/probe")
def probe_ai_key(payload: AIProbeRequest, _: User = Depends(require_admin)):
    """管理员粘贴 Key 后调用只读 /models 接口自动识别厂商并拉取最新模型列表。"""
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
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """保存 AI 网关运行配置（Key 仅保存在服务端受忽略文件中，不返回明文）。"""
    cfg = load_ai_config()
    updates = payload.model_dump(exclude_unset=True)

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
        cfg = refresh_models_for_config(cfg, force=True)

    save_ai_config(cfg)
    return get_ai_status(db, admin.id)


@router.post("/models/refresh")
def refresh_ai_models(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """强制向厂商 /models 接口重新拉取最新可用模型列表。"""
    cfg = load_ai_config()
    if not cfg.mock_mode and not cfg.api_key:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="请先配置 API Key 或开启 Mock 模式")
    cfg = refresh_models_for_config(cfg, force=True)
    save_ai_config(cfg)
    return get_ai_status(db, admin.id)


@router.get("/registry")
def get_provider_registry(_: User = Depends(require_admin)):
    """查看当前生效的厂商注册表（版本与支持厂商列表）。"""
    return load_registry().model_dump()


@router.post("/registry/update")
def update_provider_registry(payload: AIRegistryUpdateRequest, _: User = Depends(require_admin)):
    """从远程 HTTPS 地址更新厂商注册表（内置白名单与结构校验）。"""
    try:
        return fetch_and_update_registry(payload.url, allow_untrusted_domains=payload.allow_untrusted_domains)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/registry/rollback")
def rollback_provider_registry(_: User = Depends(require_admin)):
    """一键回滚厂商注册表到上一版本或内置默认版。"""
    return rollback_registry()


@router.get("/logs", response_model=list[AICallLogOut])
def list_ai_logs(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    """查看最近 50 条 AI 调用审计日志。"""
    rows = db.execute(
        select(AICallLog, User.username)
        .outerjoin(User, User.id == AICallLog.user_id)
        .order_by(AICallLog.id.desc())
        .limit(50)
    ).all()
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
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """根据粘贴的教材笔记或知识点，调用 AI 网关生成结构化变式题（默认存草稿审核）。"""
    subject = db.get(Subject, payload.subject_id)
    if subject is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="目标题库不存在")

    try:
        drafts, meta = generate_questions_via_ai(
            db=db,
            user_id=admin.id,
            material_text=payload.material_text,
            count=payload.count,
            types=list(payload.types),
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return _persist_ai_drafts(
        db=db,
        subject=subject,
        admin=admin,
        filename=f"{payload.source_group or 'AI出题'}.txt",
        file_type="text",
        method="ai_text",
        source_group=payload.source_group.strip() or "AI 变式出题",
        auto_publish=payload.auto_publish,
        drafts=drafts,
        meta=meta,
        origin="ai_variant",
    )


@router.post("/vision-import", response_model=ImportResultOut)
async def ai_vision_import(
    subject_id: int = Form(...),
    source_group: str = Form(default=""),
    extra_note: str = Form(default=""),
    page_start: int = Form(default=1),
    page_end: int = Form(default=2),
    auto_publish: bool = Form(default=False),
    file: UploadFile = File(...),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """上传题目图片（.jpg/.png/.webp）或扫描版 PDF（按页码截取最多 5 页）进行 AI 视觉识题。"""
    subject = db.get(Subject, subject_id)
    if subject is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="目标题库不存在")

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
            user_id=admin.id,
            images=images,
            extra_note=extra_note,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    group_name = source_group.strip() or Path(filename).stem
    return _persist_ai_drafts(
        db=db,
        subject=subject,
        admin=admin,
        filename=filename,
        file_type="pdf" if ext == ".pdf" else "image",
        method="ai_vision",
        source_group=group_name,
        auto_publish=auto_publish,
        drafts=drafts,
        meta=meta,
        origin="original",
    )
