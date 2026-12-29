"""艾宾浩斯遗忘曲线间隔复习服务。

知识点：间隔重复算法（Spaced Repetition）
- 答错一道题 → 加入错题本，阶段重置为 stage = 0，1 天后推送复习；
- 每次重做答对 → 阶段 +1，下次复习间隔依次拉长：1 天 → 2 天 → 4 天 → 7 天 → 15 天；
- 连续通过 5 个阶段 → 自动标记为 mastered = True（已掌握），移出待复习队列。
"""
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import WrongBook

REVIEW_INTERVALS_DAYS = [1, 2, 4, 7, 15]


def record_wrong(db: Session, user_id: int, question_id: int) -> WrongBook:
    """做错题目：加入错题本（若已存在则错题次数 +1 并重置复习阶段）。"""
    item = db.scalar(
        select(WrongBook).where(WrongBook.user_id == user_id, WrongBook.question_id == question_id)
    )
    next_time = datetime.now() + timedelta(days=REVIEW_INTERVALS_DAYS[0])
    if item is None:
        item = WrongBook(
            user_id=user_id,
            question_id=question_id,
            wrong_count=1,
            stage=0,
            next_review_at=next_time,
            mastered=False,
        )
        db.add(item)
    else:
        item.wrong_count += 1
        item.stage = 0
        item.mastered = False
        item.next_review_at = next_time
    db.flush()
    return item


def record_review_pass(db: Session, user_id: int, question_id: int) -> WrongBook | None:
    """若该题在错题本中且未掌握，答对后推进一个复习阶段。"""
    item = db.scalar(
        select(WrongBook).where(WrongBook.user_id == user_id, WrongBook.question_id == question_id)
    )
    if item is None or item.mastered:
        return item

    item.stage += 1
    if item.stage >= len(REVIEW_INTERVALS_DAYS):
        item.mastered = True
        item.next_review_at = None
    else:
        item.next_review_at = datetime.now() + timedelta(days=REVIEW_INTERVALS_DAYS[item.stage])
    db.flush()
    return item
