"""模拟考试（随机组卷、交卷自动批改、主观题自评复核）路由（/api/exams）。"""
from datetime import datetime
import random

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import AnswerRecord, ExamRecord, Favorite, Question, Subject, User
from ..schemas import (
    ExamDetailOut,
    ExamQuestionResultOut,
    ExamRecordOut,
    ExamStartRequest,
    ExamSubmitRequest,
    SelfEvalRequest,
)
from ..security import get_current_user
from ..services.grader import grade_answer
from ..services.review import record_review_pass, record_wrong
from .practice import to_practice_question

router = APIRouter(prefix="/api/exams", tags=["模拟考试"])


def _recalculate_exam_score(exam: ExamRecord, records: list[AnswerRecord]) -> float:
    """按答对题数占比折算百分制（100 分）。"""
    total = len(exam.question_ids) or 1
    correct = sum(1 for r in records if r.is_correct is True)
    return round(correct * 100.0 / total, 1)


def _build_exam_detail(db: Session, exam: ExamRecord, user_id: int, duration_minutes: int = 30) -> ExamDetailOut:
    subject = db.get(Subject, exam.subject_id)
    fav_ids = set(db.scalars(select(Favorite.question_id).where(Favorite.user_id == user_id)).all())

    q_ids = [int(qid) for qid in (exam.question_ids or [])]
    q_map = {q.id: q for q in db.scalars(select(Question).where(Question.id.in_(q_ids))).all()} if q_ids else {}

    rec_map: dict[int, AnswerRecord] = {}
    if exam.status == "submitted":
        recs = db.scalars(select(AnswerRecord).where(AnswerRecord.exam_id == exam.id)).all()
        rec_map = {r.question_id: r for r in recs}

    items: list[ExamQuestionResultOut] = []
    correct_cnt = 0
    wrong_cnt = 0
    pending_cnt = 0

    for qid in q_ids:
        q = q_map.get(qid)
        if q is None:
            continue
        pq = to_practice_question(q, fav_ids)
        if exam.status == "submitted":
            rec = rec_map.get(qid)
            is_correct = rec.is_correct if rec else False
            needs_eval = q.type == "subjective" and is_correct is None
            if is_correct is True:
                correct_cnt += 1
            elif is_correct is False:
                wrong_cnt += 1
            elif needs_eval:
                pending_cnt += 1
            items.append(
                ExamQuestionResultOut(
                    question=pq,
                    user_answer=rec.user_answer if rec else None,
                    is_correct=is_correct,
                    needs_self_eval=needs_eval,
                    correct_answer=q.answer,
                    explanation=q.explanation,
                )
            )
        else:
            # 考试进行中：绝不返回 standard answer 和 explanation
            items.append(ExamQuestionResultOut(question=pq))

    return ExamDetailOut(
        id=exam.id,
        subject_id=exam.subject_id,
        subject_name=subject.name if subject else "",
        question_count=len(items),
        score=exam.score,
        total_score=exam.total_score,
        duration_sec=exam.duration_sec,
        status=exam.status,
        created_at=exam.created_at,
        submitted_at=exam.submitted_at,
        duration_minutes=duration_minutes,
        correct_count=correct_cnt,
        wrong_count=wrong_cnt,
        pending_self_eval_count=pending_cnt,
        questions=items,
    )


@router.post("/start", response_model=ExamDetailOut, status_code=status.HTTP_201_CREATED)
def start_exam(
    payload: ExamStartRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """随机组卷开始一场模拟考试。"""
    subject = db.get(Subject, payload.subject_id)
    if subject is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="题库不存在")

    stmt = select(Question.id).where(Question.subject_id == payload.subject_id, Question.status == "published")
    if payload.types:
        stmt = stmt.where(Question.type.in_(payload.types))
    pool = list(db.scalars(stmt).all())
    if not pool:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="该条件下没有已发布的题目，无法组卷")

    pick_count = min(payload.question_count, len(pool))
    picked_ids = random.sample(pool, pick_count)

    exam = ExamRecord(
        user_id=current_user.id,
        subject_id=payload.subject_id,
        question_ids=picked_ids,
        score=0,
        total_score=100,
        duration_sec=0,
        status="ongoing",
    )
    db.add(exam)
    db.commit()
    db.refresh(exam)
    return _build_exam_detail(db, exam, current_user.id, duration_minutes=payload.duration_minutes)


@router.get("", response_model=list[ExamRecordOut])
def list_my_exams(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """查看当前用户的历史模拟考试记录。"""
    rows = db.execute(
        select(ExamRecord, Subject.name)
        .join(Subject, Subject.id == ExamRecord.subject_id)
        .where(ExamRecord.user_id == current_user.id)
        .order_by(ExamRecord.id.desc())
        .limit(30)
    ).all()
    out: list[ExamRecordOut] = []
    for exam, subj_name in rows:
        item = ExamRecordOut.model_validate(exam)
        item.subject_name = subj_name
        item.question_count = len(exam.question_ids or [])
        out.append(item)
    return out


@router.get("/{exam_id}", response_model=ExamDetailOut)
def get_exam_detail(
    exam_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    exam = db.get(ExamRecord, exam_id)
    if exam is None or (exam.user_id != current_user.id and current_user.role != "admin"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="考试记录不存在")
    return _build_exam_detail(db, exam, exam.user_id)


@router.post("/{exam_id}/submit", response_model=ExamDetailOut)
def submit_exam(
    exam_id: int,
    payload: ExamSubmitRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """整卷交卷：批量自动判分、记录 AnswerRecord、错题自动入错题本。"""
    exam = db.get(ExamRecord, exam_id)
    if exam is None or exam.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="考试记录不存在")
    if exam.status == "submitted":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="该试卷已交卷，不能重复提交")

    q_ids = [int(qid) for qid in (exam.question_ids or [])]
    q_map = {q.id: q for q in db.scalars(select(Question).where(Question.id.in_(q_ids))).all()}

    records: list[AnswerRecord] = []
    for qid in q_ids:
        q = q_map.get(qid)
        if q is None:
            continue
        user_ans = payload.answers.get(str(qid))
        is_correct = grade_answer(q.type, q.answer, user_ans)
        rec = AnswerRecord(
            user_id=current_user.id,
            question_id=qid,
            exam_id=exam.id,
            user_answer=user_ans,
            is_correct=is_correct,
        )
        db.add(rec)
        records.append(rec)

        if is_correct is False:
            record_wrong(db, current_user.id, qid)
        elif is_correct is True:
            record_review_pass(db, current_user.id, qid)

    exam.score = _recalculate_exam_score(exam, records)
    exam.duration_sec = payload.duration_sec
    exam.status = "submitted"
    exam.submitted_at = datetime.now()

    db.commit()
    db.refresh(exam)
    return _build_exam_detail(db, exam, current_user.id)


@router.post("/{exam_id}/self-eval", response_model=ExamDetailOut)
def self_eval_exam_question(
    exam_id: int,
    payload: SelfEvalRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """交卷后对试卷里的主观题进行自评，并实时重算总分与错题本。"""
    exam = db.get(ExamRecord, exam_id)
    if exam is None or exam.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="考试记录不存在")
    if exam.status != "submitted":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="请先交卷再自评")

    rec = db.scalar(
        select(AnswerRecord).where(
            AnswerRecord.exam_id == exam.id,
            AnswerRecord.question_id == payload.question_id,
        )
    )
    if rec is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="该试卷不包含此题")

    rec.is_correct = payload.is_correct
    if payload.is_correct:
        record_review_pass(db, current_user.id, payload.question_id)
    else:
        record_wrong(db, current_user.id, payload.question_id)

    all_recs = list(db.scalars(select(AnswerRecord).where(AnswerRecord.exam_id == exam.id)).all())
    exam.score = _recalculate_exam_score(exam, all_recs)

    db.commit()
    db.refresh(exam)
    return _build_exam_detail(db, exam, current_user.id)
