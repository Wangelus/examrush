"""分考纲域高频考点重要度评分引擎。

公式（对应需求池 2.2 修正版）：
    Score = 4 * C_same + 2.5 * max(0, T_same - 1) + 0.5 * min(M_other, 4) + 0.3 * min(W, 10)

维度含义：
- 考纲域（Exam Scope）= (科目, 学期, 培养层次, 专业)，默认隔离本科/专科与不同专业；
- C_same：同考纲域 +（可选同教师）下重合划到的不同班级数（最高权重）；
- T_same：同考纲域内重合划到的不同老师数（识别专业统考核心必考点）；
- M_other：跨层次/跨专业同科目出现次数（上限 4，弱权重 0.5，支持发掘本专通识必考题）；
- W：全站脱敏学生出错人数（上限 10，微调易错热度）。
"""
from collections import defaultdict
from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Question, QuestionMention, User, WrongBook


@dataclass
class ImportanceInfo:
    score: float = 0.0
    tier: str = "base"  # must / high / normal / ref / base
    label: str = ""
    same_scope_classes: list[str] = field(default_factory=list)
    same_scope_teachers: list[str] = field(default_factory=list)
    other_scope_hits: int = 0
    mention_count: int = 0
    wrong_user_count: int = 0


def _tier_and_label(score: float, c_same: int, other_hits: int, wrong_users: int) -> tuple[str, str]:
    if c_same >= 3 or score >= 12.0:
        return "must", f"🔥 极高概率必考（{c_same}班重合）" if c_same >= 2 else "🔥 极高概率必考"
    if c_same == 2 or score >= 7.0:
        return "high", f"⚡ 高频重点（{c_same}班重合）" if c_same >= 2 else "⚡ 高频重点"
    if c_same == 1 or score >= 3.5:
        return "normal", "📌 考纲划题重点"
    if other_hits > 0:
        return "ref", f"💡 跨专业/层次参考（{other_hits}次）"
    if wrong_users > 0:
        return "ref", f"⚠️ 易错题（{wrong_users}人错）"
    return "base", ""


def compute_questions_importance(
    db: Session,
    question_ids: list[int],
    semester: str = "",
    education_level: str = "",
    major: str = "",
    teacher_name: str = "",
) -> dict[int, ImportanceInfo]:
    """批量计算一组题目在指定考纲域下的动态重要度（仅 2 次 SQL 查询，零 N+1）。"""
    if not question_ids:
        return {}

    mentions = db.scalars(
        select(QuestionMention).where(QuestionMention.question_id.in_(question_ids))
    ).all()

    # 学生脱敏出错人数（仅统计 role=student，防止管理员自测污染）
    wrong_rows = db.execute(
        select(WrongBook.question_id, func.count(func.distinct(WrongBook.user_id)))
        .join(User, User.id == WrongBook.user_id)
        .where(WrongBook.question_id.in_(question_ids), User.role == "student")
        .group_by(WrongBook.question_id)
    ).all()
    wrong_map = {int(qid): int(cnt) for qid, cnt in wrong_rows}

    by_q: dict[int, list[QuestionMention]] = defaultdict(list)
    for m in mentions:
        by_q[m.question_id].append(m)

    has_scope_filter = bool(semester or education_level or major)
    result: dict[int, ImportanceInfo] = {}

    for qid in question_ids:
        q_mentions = by_q.get(qid, [])
        wrong_users = wrong_map.get(qid, 0)

        same_classes: set[str] = set()
        same_teachers: set[str] = set()
        other_hits = 0

        if not has_scope_filter and not teacher_name:
            # 未选特定考纲域时：按题目自身命中最多班次的那个考纲域作为主域
            bucket_classes: dict[tuple[str, str, str], set[str]] = defaultdict(set)
            bucket_teachers: dict[tuple[str, str, str], set[str]] = defaultdict(set)
            for m in q_mentions:
                key = (m.semester or "", m.education_level or "", m.major or "")
                bucket_classes[key].add(m.class_name or f"资料#{m.material_id or m.id}")
                if m.teacher_name:
                    bucket_teachers[key].add(m.teacher_name)
            if bucket_classes:
                best_key = max(bucket_classes, key=lambda k: len(bucket_classes[k]))
                same_classes = bucket_classes[best_key]
                same_teachers = bucket_teachers[best_key]
                other_hits = sum(len(v) for k, v in bucket_classes.items() if k != best_key)
        else:
            for m in q_mentions:
                sem_ok = (not semester) or (m.semester == semester)
                lvl_ok = (not education_level) or (m.education_level == education_level)
                maj_ok = (not major) or (m.major == major)
                if sem_ok and lvl_ok and maj_ok:
                    if m.teacher_name:
                        same_teachers.add(m.teacher_name)
                    if (not teacher_name) or (m.teacher_name == teacher_name):
                        same_classes.add(m.class_name or f"资料#{m.material_id or m.id}")
                else:
                    other_hits += 1

        c_same = len(same_classes)
        t_same = len(same_teachers)
        score = round(
            4.0 * c_same
            + 2.5 * max(0, t_same - 1)
            + 0.5 * min(other_hits, 4)
            + 0.3 * min(wrong_users, 10),
            1,
        )
        tier, label = _tier_and_label(score, c_same, other_hits, wrong_users)
        result[qid] = ImportanceInfo(
            score=score,
            tier=tier,
            label=label,
            same_scope_classes=sorted(same_classes),
            same_scope_teachers=sorted(same_teachers),
            other_scope_hits=other_hits,
            mention_count=len(q_mentions),
            wrong_user_count=wrong_users,
        )

    return result


def list_mention_facets(db: Session, subject_id: int | None = None) -> dict:
    """获取 question_mention 中存在的学期/层次/专业/教师维度选项。"""
    stmt = select(
        QuestionMention.semester,
        QuestionMention.education_level,
        QuestionMention.major,
        QuestionMention.teacher_name,
    ).distinct()
    if subject_id is not None:
        stmt = stmt.join(Question, Question.id == QuestionMention.question_id).where(Question.subject_id == subject_id)
    rows = db.execute(stmt).all()
    return {
        "semesters": sorted({r[0] for r in rows if r[0]}),
        "education_levels": sorted({r[1] for r in rows if r[1]}),
        "majors": sorted({r[2] for r in rows if r[2]}),
        "teachers": sorted({r[3] for r in rows if r[3]}),
    }
