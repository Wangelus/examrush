"""离线单文件 HTML 刷题包导出路由（/api/export）。"""
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Question, Subject, User
from ..security import get_current_user
from ..services.exporter import render_offline_quiz_html

router = APIRouter(prefix="/api/export", tags=["离线刷题包导出"])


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
