"""学生练习模式、逐题即时纠错与收藏夹路由（/api/practice）。"""
import random

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import AnswerRecord, Favorite, Question, Subject, User
from ..schemas import (
    PracticeCheckRequest,
    PracticeCheckResponse,
    PracticeListOut,
    PracticeQuestionOut,
    SelfEvalRequest,
)
from ..security import get_current_user
from ..services.grader import grade_answer
from ..services.review import record_review_pass, record_wrong

router = APIRouter(prefix="/api/practice", tags=["学生练习"])


def to_practice_question(q: Question, fav_ids: set[int]) -> PracticeQuestionOut:
    """将完整题目脱敏为学生作答对象（不暴露 answer 和 explanation）。"""
    blank_count = 0
    if q.type == "blank":
        blank_count = len(q.answer) if isinstance(q.answer, list) and len(q.answer) > 0 else 1
    item = PracticeQuestionOut.model_validate(q)
    item.blank_count = blank_count
    item.is_favorited = q.id in fav_ids
    return item


@router.get("/questions", response_model=PracticeListOut)
def get_practice_questions(
    subject_id: int,
    mode: str = Query(default="sequential", pattern="^(sequential|random)$"),
    q_type: str | None = Query(default=None, alias="type"),
    source_group: str | None = None,
    only_favorited: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """获取某科目的已发布刷题列表，支持顺序/随机、按题型、按题源、仅收藏筛选。"""
    if db.get(Subject, subject_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="题库不存在")

    # 收集该科目的全部题源分组，供前端筛选栏展示
    source_groups = sorted(
        {
            sg
            for sg in db.scalars(
                select(Question.source_group)
                .where(Question.subject_id == subject_id, Question.status == "published", Question.source_group != "")
                .distinct()
            ).all()
        }
    )

    fav_ids = set(
        db.scalars(select(Favorite.question_id).where(Favorite.user_id == current_user.id)).all()
    )

    stmt = select(Question).where(Question.subject_id == subject_id, Question.status == "published")
    if q_type:
        stmt = stmt.where(Question.type == q_type)
    if source_group:
        stmt = stmt.where(Question.source_group == source_group)
    if only_favorited:
        if not fav_ids:
            return PracticeListOut(total=0, source_groups=source_groups, items=[])
        stmt = stmt.where(Question.id.in_(fav_ids))

    questions = list(db.scalars(stmt.order_by(Question.id.asc())).all())
    if mode == "random":
        random.shuffle(questions)

    return PracticeListOut(
        total=len(questions),
        source_groups=source_groups,
        items=[to_practice_question(q, fav_ids) for q in questions],
    )


@router.post("/check", response_model=PracticeCheckResponse)
def check_practice_answer(
    payload: PracticeCheckRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """练习模式逐题核对：自动判分 → 记入答题记录 → 联动错题本（错则入本，对则推进艾宾浩斯阶段）。"""
    question = db.get(Question, payload.question_id)
    if question is None or question.status != "published":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="题目不存在或未发布")

    is_correct = grade_answer(question.type, question.answer, payload.user_answer)
    needs_self_eval = is_correct is None

    db.add(
        AnswerRecord(
            user_id=current_user.id,
            question_id=question.id,
            exam_id=None,
            user_answer=payload.user_answer,
            is_correct=is_correct,
        )
    )

    wb_added = False
    wb_stage: int | None = None
    wb_mastered = False

    if is_correct is False:
        wb = record_wrong(db, current_user.id, question.id)
        wb_added = True
        wb_stage = wb.stage
    elif is_correct is True:
        wb = record_review_pass(db, current_user.id, question.id)
        if wb is not None:
            wb_stage = wb.stage
            wb_mastered = wb.mastered

    db.commit()

    return PracticeCheckResponse(
        question_id=question.id,
        is_correct=is_correct,
        needs_self_eval=needs_self_eval,
        correct_answer=question.answer,
        explanation=question.explanation,
        wrong_book_added=wb_added,
        wrong_book_stage=wb_stage,
        wrong_book_mastered=wb_mastered,
    )


@router.post("/self-eval", response_model=PracticeCheckResponse)
def self_eval_practice_question(
    payload: SelfEvalRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """主观题一键自评（我做对了 / 我做错了），同样驱动错题本闭环。"""
    question = db.get(Question, payload.question_id)
    if question is None or question.status != "published":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="题目不存在")

    # 更新最近一次练习答题记录；若还没点过核对则补一条记录
    latest = db.scalar(
        select(AnswerRecord)
        .where(
            AnswerRecord.user_id == current_user.id,
            AnswerRecord.question_id == question.id,
            AnswerRecord.exam_id.is_(None),
        )
        .order_by(AnswerRecord.id.desc())
        .limit(1)
    )
    if latest is not None:
        latest.is_correct = payload.is_correct
    else:
        db.add(
            AnswerRecord(
                user_id=current_user.id,
                question_id=question.id,
                exam_id=None,
                user_answer=None,
                is_correct=payload.is_correct,
            )
        )

    wb_added = False
    wb_stage: int | None = None
    wb_mastered = False
    if payload.is_correct:
        wb = record_review_pass(db, current_user.id, question.id)
        if wb is not None:
            wb_stage = wb.stage
            wb_mastered = wb.mastered
    else:
        wb = record_wrong(db, current_user.id, question.id)
        wb_added = True
        wb_stage = wb.stage

    db.commit()

    return PracticeCheckResponse(
        question_id=question.id,
        is_correct=payload.is_correct,
        needs_self_eval=False,
        correct_answer=question.answer,
        explanation=question.explanation,
        wrong_book_added=wb_added,
        wrong_book_stage=wb_stage,
        wrong_book_mastered=wb_mastered,
    )


@router.post("/favorites/{question_id}")
def toggle_favorite(
    question_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """收藏 / 取消收藏题目。"""
    question = db.get(Question, question_id)
    if question is None or question.status != "published":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="题目不存在")

    existing = db.scalar(
        select(Favorite).where(Favorite.user_id == current_user.id, Favorite.question_id == question_id)
    )
    if existing is not None:
        db.delete(existing)
        db.commit()
        return {"question_id": question_id, "favorited": False}

    db.add(Favorite(user_id=current_user.id, question_id=question_id))
    db.commit()
    return {"question_id": question_id, "favorited": True}
