"""多格式资料导入路由（/api/imports）。

知识点：文件上传与流水线解耦
- 路由层只负责"接文件、做大小与格式校验、落库记录 ImportJob"；
- 具体的 Word/PDF 提取与正则拆题全部交给 services/parsers/，方便单独做单元测试。
- 导入出来的题目默认 status="draft"（草稿），管理员确认无误后再一键发布，防止脏数据污染题库。
"""
from collections import Counter
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import ImportJob, Question, Subject, User
from ..schemas import ImportJobOut, ImportResultOut, QuestionOut, TextImportRequest
from ..security import require_admin
from ..services.parsers import extract_docx_text, extract_pdf_text, parse_questions_from_text, parse_skill_html

router = APIRouter(prefix="/api/imports", tags=["资料导入"])

ALLOWED_EXTENSIONS = {".docx", ".md", ".txt", ".pdf", ".html"}
MAX_FILE_SIZE_BYTES = 15 * 1024 * 1024  # 单文件上限 15MB


def _save_parsed_questions(
    db: Session,
    subject: Subject,
    user: User,
    filename: str,
    file_type: str,
    text: str,
    source_group: str,
    auto_publish: bool,
    extra_msg: str = "",
) -> ImportResultOut:
    parsed = parse_questions_from_text(text, source_group=source_group)

    job = ImportJob(
        subject_id=subject.id,
        user_id=user.id,
        filename=filename,
        file_type=file_type,
        method="rule",
        status="done" if parsed else "failed",
        question_count=len(parsed),
        message=(
            f"规则引擎成功拆出 {len(parsed)} 道题" + (f"（{extra_msg}）" if extra_msg else "")
            if parsed
            else (extra_msg or "未能按常规题号格式识别出题目，请检查排版或等待第⑤阶段使用 AI 智能抽题")
        ),
    )
    db.add(job)
    db.flush()

    created: list[Question] = []
    status_value = "published" if auto_publish else "draft"
    for pq in parsed:
        q = Question(
            subject_id=subject.id,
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
            status=status_value,
        )
        db.add(q)
        created.append(q)

    db.commit()
    db.refresh(job)
    for q in created[:10]:
        db.refresh(q)

    job_out = ImportJobOut.model_validate(job)
    job_out.subject_name = subject.name
    return ImportResultOut(
        job=job_out,
        imported_count=len(created),
        type_summary=dict(Counter(q.type for q in created)),
        preview=[QuestionOut.model_validate(q) for q in created[:10]],
    )


@router.get("", response_model=list[ImportJobOut])
def list_import_jobs(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.execute(
        select(ImportJob, Subject.name)
        .join(Subject, Subject.id == ImportJob.subject_id)
        .order_by(ImportJob.id.desc())
        .limit(50)
    ).all()
    out: list[ImportJobOut] = []
    for job, subject_name in rows:
        item = ImportJobOut.model_validate(job)
        item.subject_name = subject_name
        out.append(item)
    return out


@router.post("/upload", response_model=ImportResultOut)
async def upload_and_import(
    subject_id: int = Form(...),
    source_group: str = Form(default=""),
    auto_publish: bool = Form(default=False),
    file: UploadFile = File(...),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """上传 .docx / .md / .txt / .pdf 文件并按规则自动拆题入库。"""
    subject = db.get(Subject, subject_id)
    if subject is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="目标题库不存在")

    filename = file.filename or "untitled"
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"暂不支持 {ext or '该'} 格式，当前规则导入支持：{', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="上传文件为空")
    if len(raw_bytes) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="单文件不能超过 15MB")

    group_name = source_group.strip() or Path(filename).stem
    extra_msg = ""

    # Skill / ExamRush 单文件 HTML 专属解析通道（安全无 eval）
    if ext == ".html":
        try:
            html_text = raw_bytes.decode("utf-8-sig")
        except UnicodeDecodeError:
            html_text = raw_bytes.decode("gbk", errors="ignore")
        try:
            skill_items = parse_skill_html(html_text, fallback_source_group=group_name)
        except Exception as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Skill HTML 解析失败：{exc}") from exc

        job = ImportJob(
            subject_id=subject.id,
            user_id=admin.id,
            filename=filename,
            file_type="html",
            method="skill_html",
            status="done" if skill_items else "failed",
            question_count=len(skill_items),
            message=f"Skill HTML 安全解析器成功抽取 {len(skill_items)} 道题" if skill_items else "未从 HTML 中抽取到题目",
        )
        db.add(job)
        db.flush()

        created: list[Question] = []
        status_value = "published" if auto_publish else "draft"
        for item in skill_items:
            pq = item.question
            q = Question(
                subject_id=subject.id,
                import_job_id=job.id,
                chapter=pq.chapter,
                type=pq.type,
                stem=pq.stem,
                options=pq.options,
                answer=pq.answer,
                explanation=pq.explanation,
                hint=pq.hint,
                difficulty=item.difficulty,
                source_group=pq.source_group,
                source_badge=pq.source_badge,
                origin=item.origin,
                status=status_value,
            )
            db.add(q)
            created.append(q)

        db.commit()
        db.refresh(job)
        for q in created[:10]:
            db.refresh(q)

        job_out = ImportJobOut.model_validate(job)
        job_out.subject_name = subject.name
        return ImportResultOut(
            job=job_out,
            imported_count=len(created),
            type_summary=dict(Counter(q.type for q in created)),
            preview=[QuestionOut.model_validate(q) for q in created[:10]],
        )

    try:
        if ext == ".docx":
            text = extract_docx_text(raw_bytes)
        elif ext in (".md", ".txt"):
            try:
                text = raw_bytes.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = raw_bytes.decode("gbk", errors="ignore")
        elif ext == ".pdf":
            pdf_res = extract_pdf_text(raw_bytes)
            if pdf_res.is_scanned:
                extra_msg = f"检测到共 {pdf_res.page_count} 页，几乎无可选文字层（疑似扫描版 PDF），请在第⑤阶段启用 AI 视觉识别"
            else:
                extra_msg = f"共读取 {pdf_res.page_count} 页文字层"
            text = pdf_res.text
        else:
            text = ""
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"文件解析失败：{exc}") from exc

    return _save_parsed_questions(
        db=db,
        subject=subject,
        user=admin,
        filename=filename,
        file_type=ext.lstrip("."),
        text=text,
        source_group=group_name,
        auto_publish=auto_publish,
        extra_msg=extra_msg,
    )


@router.post("/text", response_model=ImportResultOut)
def import_from_text(
    payload: TextImportRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """直接粘贴纯文本 / Markdown 题库并解析入库。"""
    subject = db.get(Subject, payload.subject_id)
    if subject is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="目标题库不存在")

    group_name = payload.source_group.strip() or "手动粘贴"
    return _save_parsed_questions(
        db=db,
        subject=subject,
        user=admin,
        filename=f"{group_name}.txt",
        file_type="text",
        text=payload.content,
        source_group=group_name,
        auto_publish=payload.auto_publish,
    )
