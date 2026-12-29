"""离线单文件 HTML 刷题包与学生自主定制导出路由（/api/export）。"""
from datetime import datetime
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Favorite, ImportJob, Question, Subject, User, WrongBook
from ..security import get_current_user
from ..services.exporter import (
    render_custom_offline_html,
    render_offline_quiz_html,
    render_questions_markdown,
)
from ..services.importance import compute_questions_importance

router = APIRouter(prefix="/api/export", tags=["离线刷题包与自主导出"])


@router.get("/subjects/{subject_id}/offline-html")
def export_subject_offline_html(
    subject_id: int,
    include_drafts: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """将指定科目导出为 100% 离线单文件交互刷题 HTML（零外部 CDN，手机/电脑双击即可刷）。"""
    subject = db.get(Subject, subject_id)
    if subject is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="题库不存在")

    stmt = select(Question).where(Question.subject_id == subject_id).order_by(Question.id.asc())
    if not (include_drafts and current_user.role == "admin"):
        stmt = stmt.where(Question.status == "published")

    questions = list(db.scalars(stmt).all())
    if not questions:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="该科目暂无可导出的已发布题目")

    html_content = render_offline_quiz_html(subject, questions)
    filename = f"{subject.name}-离线刷题包.html"
    encoded_name = quote(filename)

    return Response(
        content=html_content.encode("utf-8"),
        media_type="text/html; charset=utf-8",
        headers={
            "Content-Disposition": f"attachment; filename=\"examrush_offline.html\"; filename*=UTF-8''{encoded_name}"
        },
    )


@router.get("/custom")
def export_custom_pack(
    scope: str = Query(..., pattern="^(wrongbook|favorites|high_freq|subject)$"),
    fmt: str = Query(default="html", alias="format", pattern="^(html|md)$"),
    subject_id: int | None = None,
    semester: str = "",
    education_level: str = "",
    major: str = "",
    teacher_name: str = "",
    only_due: bool = False,
    top_n: int = Query(default=30, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """学生自主定制导出：支持导出「我的错题本 / 我的收藏夹 / 考纲域高频必考题 / 整科题库」为离线 HTML 或 Markdown。"""
    subject = db.get(Subject, subject_id) if subject_id else None
    subj_prefix = f"{subject.name}-" if subject else ""
    questions: list[Question] = []

    if scope == "wrongbook":
        stmt = (
            select(Question, WrongBook)
            .join(WrongBook, WrongBook.question_id == Question.id)
            .where(WrongBook.user_id == current_user.id, WrongBook.mastered.is_(False))
            .order_by(WrongBook.wrong_count.desc(), WrongBook.id.desc())
        )
        if subject_id is not None:
            stmt = stmt.where(Question.subject_id == subject_id)
        rows = db.execute(stmt).all()
        now = datetime.now()
        for q, wb in rows:
            if only_due and wb.next_review_at is not None and wb.next_review_at > now:
                continue
            questions.append(q)
        title = f"{subj_prefix}我的错题冲刺本"
        desc = f"由 {current_user.nickname or current_user.username} 自主导出的未掌握错题专属复习包"
        storage_key = f"examrush_wrongbook_u{current_user.id}_s{subject_id or 0}_v1"

    elif scope == "favorites":
        stmt = (
            select(Question)
            .join(Favorite, Favorite.question_id == Question.id)
            .where(Favorite.user_id == current_user.id, Question.status == "published")
            .order_by(Favorite.id.desc())
        )
        if subject_id is not None:
            stmt = stmt.where(Question.subject_id == subject_id)
        questions = list(db.scalars(stmt).all())
        title = f"{subj_prefix}我的收藏精选集"
        desc = f"由 {current_user.nickname or current_user.username} 自主导出的收藏夹题集"
        storage_key = f"examrush_fav_u{current_user.id}_s{subject_id or 0}_v1"

    elif scope == "high_freq":
        stmt = select(Question).where(Question.status == "published")
        if subject_id is not None:
            stmt = stmt.where(Question.subject_id == subject_id)
        pool = list(db.scalars(stmt).all())
        imp_map = compute_questions_importance(
            db,
            [q.id for q in pool],
            semester=semester,
            education_level=education_level,
            major=major,
            teacher_name=teacher_name,
        )
        ranked = [q for q in pool if imp_map[q.id].score > 0]
        ranked.sort(key=lambda q: (-imp_map[q.id].score, q.id))
        questions = (ranked or pool)[:top_n]
        scope_tag = "·".join(x for x in (education_level, major, teacher_name) if x) or "全校综合"
        title = f"{subj_prefix}高频必考冲刺集（{scope_tag}）"
        desc = f"按考纲域重要度公式排序精选 Top {len(questions)} 题"
        storage_key = f"examrush_highfreq_s{subject_id or 0}_v1"

    else:  # subject
        if subject is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="整科导出请指定 subject_id")
        questions = list(
            db.scalars(
                select(Question)
                .where(Question.subject_id == subject_id, Question.status == "published")
                .order_by(Question.id.asc())
            ).all()
        )
        title = subject.name
        desc = subject.description or "整科已发布题库导出"
        storage_key = f"examrush_offline_subject_{subject.id}_v1"

    if not questions:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="当前筛选条件下没有可导出的题目")

    if fmt == "md":
        content = render_questions_markdown(title, desc, questions)
        encoded = quote(f"{title}.md")
        return Response(
            content=content.encode("utf-8"),
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f"attachment; filename=\"examrush_export.md\"; filename*=UTF-8''{encoded}"},
        )

    content = render_custom_offline_html(title, desc, storage_key, questions)
    encoded = quote(f"{title}.html")
    return Response(
        content=content.encode("utf-8"),
        media_type="text/html; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename=\"examrush_export.html\"; filename*=UTF-8''{encoded}"},
    )


@router.get("/jobs/{job_id}")
def export_import_job_pack(
    job_id: int,
    fmt: str = Query(default="html", alias="format", pattern="^(html|md)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """导出指定 AI/导入任务产出的题目包（仅限任务创建者本人或管理员），方便学生将自费生成的题目一键导出离线刷题。"""
    job = db.get(ImportJob, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="导入/生成记录不存在")
    if job.user_id != current_user.id and current_user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权导出他人的生成记录")

    questions = list(
        db.scalars(select(Question).where(Question.import_job_id == job.id).order_by(Question.id.asc())).all()
    )
    if not questions:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="该批次暂无可导出的题目")

    subject = db.get(Subject, job.subject_id)
    title = f"{subject.name + '-' if subject else ''}{job.filename.rsplit('.', 1)[0]}"
    desc = f"由 {current_user.nickname or current_user.username} 通过 AI 刷题助手生成（{job.message}）"
    storage_key = f"examrush_ai_job_{job.id}_v1"

    if fmt == "md":
        content = render_questions_markdown(title, desc, questions)
        encoded = quote(f"{title}.md")
        return Response(
            content=content.encode("utf-8"),
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f"attachment; filename=\"examrush_ai.md\"; filename*=UTF-8''{encoded}"},
        )

    content = render_custom_offline_html(title, desc, storage_key, questions)
    encoded = quote(f"{title}.html")
    return Response(
        content=content.encode("utf-8"),
        media_type="text/html; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename=\"examrush_ai.html\"; filename*=UTF-8''{encoded}"},
    )
