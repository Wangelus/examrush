"""错题本与艾宾浩斯间隔复习路由（/api/wrongbook）。"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Question, Subject, User, WrongBook
from ..schemas import QuestionOut, WrongBookItemOut, WrongBookSummaryOut
from ..security import get_current_user

router = APIRouter(prefix="/api/wrongbook", tags=["错题本与间隔复习"])


@router.get("", response_model=WrongBookSummaryOut)
def list_wrong_book(
    subject_id: int | None = None,
    only_due: bool = False,
    include_mastered: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """查询个人错题本，返回统计摘要 + 错题列表（支持只看今日待复习）。"""
    stmt = (
        select(WrongBook, Question, Subject.name)
        .join(Question, Question.id == WrongBook.question_id)
        .join(Subject, Subject.id == Question.subject_id)
        .where(WrongBook.user_id == current_user.id)
        .order_by(WrongBook.mastered.asc(), WrongBook.next_review_at.asc(), WrongBook.id.desc())
    )
    if subject_id is not None:
        stmt = stmt.where(Question.subject_id == subject_id)

    rows = db.execute(stmt).all()
    now = datetime.now()

    total = len(rows)
    active_count = 0
    due_count = 0
    mastered_count = 0
    items: list[WrongBookItemOut] = []

    for wb, q, subj_name in rows:
        is_due = (not wb.mastered) and (wb.next_review_at is None or wb.next_review_at <= now)
        if wb.mastered:
            mastered_count += 1
        else:
            active_count += 1
            if is_due:
                due_count += 1

        if wb.mastered and not include_mastered:
            continue
        if only_due and not is_due:
            continue

        items.append(
            WrongBookItemOut(
                id=wb.id,
                question_id=q.id,
                subject_id=q.subject_id,
                subject_name=subj_name,
                wrong_count=wb.wrong_count,
                stage=wb.stage,
                next_review_at=wb.next_review_at,
                mastered=wb.mastered,
                is_due=is_due,
                question=QuestionOut.model_validate(q),
            )
        )

    return WrongBookSummaryOut(
        total=total,
        active_count=active_count,
        due_count=due_count,
        mastered_count=mastered_count,
        items=items,
    )


@router.post("/{question_id}/master")
def mark_mastered(
    question_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """手动将错题标为已掌握（销项）。"""
    wb = db.scalar(
        select(WrongBook).where(WrongBook.user_id == current_user.id, WrongBook.question_id == question_id)
    )
    if wb is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="错题记录不存在")
    wb.mastered = True
    wb.next_review_at = None
    db.commit()
    return {"question_id": question_id, "mastered": True}


@router.delete("/{question_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_wrong_item(
    question_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    wb = db.scalar(
        select(WrongBook).where(WrongBook.user_id == current_user.id, WrongBook.question_id == question_id)
    )
    if wb is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="错题记录不存在")
    db.delete(wb)
    db.commit()
