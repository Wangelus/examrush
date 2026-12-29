"""错题本与艾宾浩斯间隔复习路由（/api/wrongbook）。"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Question, Subject, User, WrongBook
from ..schemas import (
    GlobalWrongBookOut,
    GlobalWrongQuestionOut,
    PseudonymWrongDetailOut,
    QuestionOut,
    WrongBookItemOut,
    WrongBookSummaryOut,
)
from ..security import get_current_user, require_admin

router = APIRouter(prefix="/api/wrongbook", tags=["错题本与间隔复习"])


def _pseudonym(user: User) -> str:
    """将用户 ID 脱敏为伪号：学生 S002、管理员 A001，避免直接暴露真实姓名/学号。"""
    prefix = "A" if user.role == "admin" else "S"
    return f"{prefix}{user.id:03d}"


@router.get("/all", response_model=GlobalWrongBookOut)
def list_global_wrong_book(
    subject_id: int | None = None,
    include_admin: bool = False,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """全站总错题库（仅管理员）：按题目聚合出错人数/总错次并做伪号脱敏，默认排除管理员自测数据。"""
    stmt = (
        select(WrongBook, Question, Subject.name, User)
        .join(Question, Question.id == WrongBook.question_id)
        .join(Subject, Subject.id == Question.subject_id)
        .join(User, User.id == WrongBook.user_id)
    )
    if not include_admin:
        stmt = stmt.where(User.role == "student")
    if subject_id is not None:
        stmt = stmt.where(Question.subject_id == subject_id)

    rows = db.execute(stmt).all()

    grouped: dict[int, dict] = {}
    affected_user_ids: set[int] = set()
    total_wrong_events = 0

    for wb, q, subj_name, u in rows:
        affected_user_ids.add(u.id)
        total_wrong_events += wb.wrong_count

        bucket = grouped.get(q.id)
        if bucket is None:
            bucket = {
                "question": q,
                "subject_name": subj_name,
                "students": [],
                "total_wrong_count": 0,
                "active_user_count": 0,
            }
            grouped[q.id] = bucket

        bucket["total_wrong_count"] += wb.wrong_count
        if not wb.mastered:
            bucket["active_user_count"] += 1
        bucket["students"].append(
            PseudonymWrongDetailOut(
                code=_pseudonym(u),
                role=u.role,
                wrong_count=wb.wrong_count,
                stage=wb.stage,
                mastered=wb.mastered,
            )
        )

    items: list[GlobalWrongQuestionOut] = []
    for qid, b in grouped.items():
        students_sorted = sorted(b["students"], key=lambda s: (-s.wrong_count, s.code))
        items.append(
            GlobalWrongQuestionOut(
                question_id=qid,
                subject_id=b["question"].subject_id,
                subject_name=b["subject_name"],
                wrong_user_count=len(students_sorted),
                active_user_count=b["active_user_count"],
                total_wrong_count=b["total_wrong_count"],
                question=QuestionOut.model_validate(b["question"]),
                students=students_sorted,
            )
        )

    # 按「累计出错人数 DESC → 总错次 DESC → 题号 ASC」排序，高频易错题置顶
    items.sort(key=lambda x: (-x.wrong_user_count, -x.total_wrong_count, x.question_id))

    return GlobalWrongBookOut(
        total_questions=len(items),
        total_wrong_events=total_wrong_events,
        affected_users=len(affected_user_ids),
        include_admin=include_admin,
        items=items,
    )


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
