"""学习数据统计与 ECharts 看板接口（/api/stats）。"""
from collections import defaultdict
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import AICallLog, AnswerRecord, ExamRecord, Favorite, Question, Subject, User, WrongBook
from ..security import get_current_user
from ..services.importance import compute_questions_importance, list_mention_facets

router = APIRouter(prefix="/api/stats", tags=["学习统计看板"])

TYPE_NAMES = {
    "single": "单选题",
    "multi": "多选题",
    "judge": "判断题",
    "blank": "填空题",
    "subjective": "简答/计算",
}


@router.get("/overview")
def stats_overview(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """返回个人学习统计（KPI、近7天趋势、各题型正确率、科目掌握度、模考成绩曲线），管理员附带全站汇总。"""
    now = datetime.now()

    # 1. 个人作答记录（关联题型与科目）
    ans_rows = db.execute(
        select(AnswerRecord, Question.type, Question.subject_id)
        .join(Question, Question.id == AnswerRecord.question_id)
        .where(AnswerRecord.user_id == current_user.id)
    ).all()

    total_answered = len(ans_rows)
    graded_rows = [(rec, qt, sid) for rec, qt, sid in ans_rows if rec.is_correct is not None]
    total_correct = sum(1 for rec, _, _ in graded_rows if rec.is_correct is True)
    overall_accuracy = round(total_correct * 100.0 / len(graded_rows), 1) if graded_rows else 0.0

    # 2. 近 7 天每日刷题趋势
    today = now.date()
    day_keys = [(today - timedelta(days=offset)).isoformat() for offset in range(6, -1, -1)]
    day_stats = {d: {"answered": 0, "graded": 0, "correct": 0} for d in day_keys}
    for rec, _, _ in ans_rows:
        if rec.created_at is None:
            continue
        dk = rec.created_at.date().isoformat()
        if dk in day_stats:
            day_stats[dk]["answered"] += 1
            if rec.is_correct is not None:
                day_stats[dk]["graded"] += 1
                if rec.is_correct:
                    day_stats[dk]["correct"] += 1

    daily_trend = [
        {
            "date": dk[5:],  # MM-DD
            "answered": day_stats[dk]["answered"],
            "correct": day_stats[dk]["correct"],
            "accuracy": (
                round(day_stats[dk]["correct"] * 100.0 / day_stats[dk]["graded"], 1)
                if day_stats[dk]["graded"]
                else 0.0
            ),
        }
        for dk in day_keys
    ]

    # 3. 各题型正确率分布
    type_buckets: dict[str, dict[str, int]] = {t: {"total": 0, "graded": 0, "correct": 0} for t in TYPE_NAMES}
    for rec, qt, _ in ans_rows:
        if qt not in type_buckets:
            continue
        type_buckets[qt]["total"] += 1
        if rec.is_correct is not None:
            type_buckets[qt]["graded"] += 1
            if rec.is_correct:
                type_buckets[qt]["correct"] += 1

    type_accuracy = [
        {
            "type": t,
            "label": TYPE_NAMES[t],
            "total": type_buckets[t]["total"],
            "correct": type_buckets[t]["correct"],
            "accuracy": (
                round(type_buckets[t]["correct"] * 100.0 / type_buckets[t]["graded"], 1)
                if type_buckets[t]["graded"]
                else 0.0
            ),
        }
        for t in TYPE_NAMES
    ]

    # 4. 科目掌握度统计
    subjects = list(db.scalars(select(Subject).order_by(Subject.id.asc())).all())
    pub_counts = dict(
        db.execute(
            select(Question.subject_id, func.count())
            .where(Question.status == "published")
            .group_by(Question.subject_id)
        ).all()
    )
    wb_rows = db.execute(
        select(WrongBook, Question.subject_id)
        .join(Question, Question.id == WrongBook.question_id)
        .where(WrongBook.user_id == current_user.id)
    ).all()

    active_wrong = 0
    due_wrong = 0
    subj_wrong_map: dict[int, int] = defaultdict(int)
    for wb, sid in wb_rows:
        if not wb.mastered:
            active_wrong += 1
            subj_wrong_map[sid] += 1
            if wb.next_review_at is None or wb.next_review_at <= now:
                due_wrong += 1

    subj_answered: dict[int, set[int]] = defaultdict(set)
    subj_graded: dict[int, int] = defaultdict(int)
    subj_correct: dict[int, int] = defaultdict(int)
    for rec, _, sid in ans_rows:
        subj_answered[sid].add(rec.question_id)
        if rec.is_correct is not None:
            subj_graded[sid] += 1
            if rec.is_correct:
                subj_correct[sid] += 1

    subject_mastery = [
        {
            "subject_id": s.id,
            "subject_name": s.name,
            "published_count": int(pub_counts.get(s.id, 0)),
            "practiced_unique": len(subj_answered[s.id]),
            "accuracy": (
                round(subj_correct[s.id] * 100.0 / subj_graded[s.id], 1) if subj_graded[s.id] else 0.0
            ),
            "active_wrong_count": subj_wrong_map[s.id],
        }
        for s in subjects
    ]

    # 5. 最近 10 次已交卷模拟考试成绩曲线
    exam_rows = db.execute(
        select(ExamRecord, Subject.name)
        .join(Subject, Subject.id == ExamRecord.subject_id)
        .where(ExamRecord.user_id == current_user.id, ExamRecord.status == "submitted")
        .order_by(ExamRecord.id.asc())
        .limit(10)
    ).all()
    exam_scores = [
        {
            "exam_id": e.id,
            "label": f"#{e.id}",
            "subject_name": sname,
            "score": e.score,
            "date": e.submitted_at.strftime("%m-%d %H:%M") if e.submitted_at else "",
        }
        for e, sname in exam_rows
    ]
    avg_exam_score = round(sum(x["score"] for x in exam_scores) / len(exam_scores), 1) if exam_scores else 0.0

    favorite_count = int(
        db.scalar(select(func.count()).select_from(Favorite).where(Favorite.user_id == current_user.id)) or 0
    )

    result = {
        "kpis": {
            "total_answered": total_answered,
            "overall_accuracy": overall_accuracy,
            "exam_count": len(exam_scores),
            "avg_exam_score": avg_exam_score,
            "active_wrong_count": active_wrong,
            "due_wrong_count": due_wrong,
            "favorite_count": favorite_count,
        },
        "daily_trend": daily_trend,
        "type_accuracy": type_accuracy,
        "subject_mastery": subject_mastery,
        "exam_scores": exam_scores,
        "platform": None,
    }

    # 6. 管理员专属：全站平台运行概览
    if current_user.role == "admin":
        total_users = int(db.scalar(select(func.count()).select_from(User)) or 0)
        total_students = int(db.scalar(select(func.count()).select_from(User).where(User.role == "student")) or 0)
        total_pub = int(db.scalar(select(func.count()).select_from(Question).where(Question.status == "published")) or 0)
        total_draft = int(db.scalar(select(func.count()).select_from(Question).where(Question.status == "draft")) or 0)
        ai_calls = int(db.scalar(select(func.count()).select_from(AICallLog)) or 0)
        ai_tokens = int(
            db.scalar(select(func.coalesce(func.sum(AICallLog.prompt_tokens + AICallLog.completion_tokens), 0))) or 0
        )
        result["platform"] = {
            "total_users": total_users,
            "total_students": total_students,
            "total_subjects": len(subjects),
            "published_questions": total_pub,
            "draft_questions": total_draft,
            "ai_calls": ai_calls,
            "ai_tokens": ai_tokens,
        }

    return result


@router.get("/high-frequency")
def high_frequency_radar(
    subject_id: int | None = None,
    semester: str = "",
    education_level: str = "",
    major: str = "",
    teacher_name: str = "",
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """分考纲域高频考点频率分布与重要度排行（供 ECharts 图表与必考清单使用）。"""
    stmt = (
        select(Question, Subject.name)
        .join(Subject, Subject.id == Question.subject_id)
        .where(Question.status == "published")
    )
    if subject_id is not None:
        stmt = stmt.where(Question.subject_id == subject_id)
    rows = db.execute(stmt).all()

    q_ids = [q.id for q, _ in rows]
    imp_map = compute_questions_importance(
        db,
        q_ids,
        semester=semester,
        education_level=education_level,
        major=major,
        teacher_name=teacher_name,
    )

    tier_defs = [
        ("must", "极高概率必考"),
        ("high", "高频重点"),
        ("normal", "考纲划题重点"),
        ("ref", "跨专业/易错参考"),
        ("base", "常规题"),
    ]
    tier_counts = {k: 0 for k, _ in tier_defs}

    scored_rows = []
    for q, sname in rows:
        info = imp_map[q.id]
        tier_counts[info.tier] = tier_counts.get(info.tier, 0) + 1
        if info.score > 0:
            scored_rows.append((info.score, q, sname, info))

    scored_rows.sort(key=lambda x: (-x[0], x[1].id))

    top_questions = [
        {
            "question_id": q.id,
            "subject_id": q.subject_id,
            "subject_name": sname,
            "type": q.type,
            "type_label": TYPE_NAMES.get(q.type, q.type),
            "stem": q.stem[:140],
            "score": info.score,
            "tier": info.tier,
            "label": info.label,
            "same_scope_classes": info.same_scope_classes,
            "other_scope_hits": info.other_scope_hits,
            "wrong_user_count": info.wrong_user_count,
        }
        for _, q, sname, info in scored_rows[:15]
    ]

    return {
        "total_questions": len(rows),
        "highlighted_count": len(scored_rows),
        "facets": list_mention_facets(db, subject_id=subject_id),
        "distribution": [{"tier": k, "label": lbl, "count": tier_counts[k]} for k, lbl in tier_defs],
        "top_questions": top_questions,
    }
