"""社区资料去重、众审状态机、同考纲域双份资料比对与题目级去重服务。

知识点：
1. 内容寻址去重（SHA-256）：
   - 对统一转成 Markdown 后的文本去除多余空行和空白，计算 SHA-256 指纹；
   - 相同卷子被不同同学反复上传时，数据库只保存 1 份正文，通过 confirmations 追加"印证记录"，避免存储冗余。
2. 题目级相似度去重（difflib.SequenceMatcher）：
   - 将社区资料拆题入库时，先与同科目已有题干做归一化精确/高相似度比对（≥ 0.85）；
   - 命中已有题目时不新建重复题，只在 question_mention 表追加一条考纲域提及记录，同时累积高频考点权重。
3. 社区双份资料比对（Overlap Diff）：
   - 支持对比同老师不同班的划重点资料，找出「共同划到的高频重合部分」与「各自独有差异」。
"""
from difflib import SequenceMatcher
import hashlib
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Question, StudyMaterial
from .parsers import parse_questions_from_text

VERIFIED_NET_THRESHOLD = 3
FOLDED_NET_THRESHOLD = -3


def normalize_text_for_hash(text: str) -> str:
    """将 Markdown 文本归一化（去 BOM、统一换行、合并空白），用于稳定计算 SHA-256。"""
    cleaned = text.replace("\ufeff", "").replace("\r\n", "\n").replace("\r", "\n")
    lines = [" ".join(line.split()) for line in cleaned.split("\n")]
    non_empty = [l for l in lines if l]
    return "\n".join(non_empty).lower()


def compute_content_hash(text: str) -> str:
    return hashlib.sha256(normalize_text_for_hash(text).encode("utf-8")).hexdigest()


def recompute_review_status(material: StudyMaterial) -> str:
    """根据净赞数自动流转众审状态：≥3 精选、≤-3 折叠、其余众审中。"""
    net = (material.upvotes or 0) - (material.downvotes or 0)
    if net >= VERIFIED_NET_THRESHOLD:
        material.review_status = "verified"
    elif net <= FOLDED_NET_THRESHOLD:
        material.review_status = "folded"
    else:
        material.review_status = "reviewing"
    return material.review_status


def normalize_stem(stem: str) -> str:
    """题干归一化：去开头题号、分值标注、下划线空白与标点，用于题目级去重比对。"""
    s = stem.strip().lower()
    s = re.sub(r"^(?:第?\d+[.．、)）]\s*)", "", s)
    s = re.sub(r"[（(]\s*\d+\s*分\s*[）)]", "", s)
    s = re.sub(r"[\s_＿\-—.,，。?!？！:：;；()（）\[\]【】\"'“”‘’]+", "", s)
    return s


def find_similar_question(db: Session, subject_id: int, stem: str, threshold: float = 0.85) -> Question | None:
    """在同科目内查找是否已存在相同或高度相似的题干，避免重复入库。"""
    target = normalize_stem(stem)
    if len(target) < 4:
        return None

    existing = db.scalars(select(Question).where(Question.subject_id == subject_id)).all()
    best_q: Question | None = None
    best_ratio = 0.0

    for q in existing:
        cand = normalize_stem(q.stem)
        if not cand:
            continue
        if cand == target:
            return q
        # 长度相差过大直接跳过，提升比对速度
        if abs(len(cand) - len(target)) / max(len(cand), len(target)) > 0.35:
            continue
        ratio = SequenceMatcher(None, target, cand).ratio()
        if ratio >= threshold and ratio > best_ratio:
            best_ratio = ratio
            best_q = q
    return best_q


def _extract_comparable_units(md: str) -> list[str]:
    """将一份 Markdown 资料切分为可比对的知识要点或题目单元。"""
    parsed_qs = parse_questions_from_text(md)
    if len(parsed_qs) >= 2:
        return [q.stem.strip() for q in parsed_qs if q.stem.strip()]

    units: list[str] = []
    for raw_line in md.replace("\r\n", "\n").split("\n"):
        line = raw_line.strip()
        if not line or line.startswith("| ---") or line.startswith("```"):
            continue
        # 去掉 Markdown 标题与列表前缀
        cleaned = re.sub(r"^(?:#{1,6}\s*|[-*+]\s+|\d+[.．、)）]\s*)", "", line).strip()
        if len(cleaned) >= 5:
            units.append(cleaned)
    return units


def compare_two_materials(md_a: str, md_b: str, threshold: float = 0.72) -> dict:
    """对比两份社区资料，找出共同划到的高频重合考点与各自独有内容。"""
    units_a = _extract_comparable_units(md_a)
    units_b = _extract_comparable_units(md_b)

    norm_b = [normalize_stem(u) for u in units_b]
    matched_b_indices: set[int] = set()
    common_items: list[dict] = []
    only_in_a: list[str] = []

    for ua in units_a:
        na = normalize_stem(ua)
        if not na:
            continue
        best_idx = -1
        best_sim = 0.0
        for idx, nb in enumerate(norm_b):
            if idx in matched_b_indices or not nb:
                continue
            if na == nb:
                best_idx = idx
                best_sim = 1.0
                break
            sim = SequenceMatcher(None, na, nb).ratio()
            if sim >= threshold and sim > best_sim:
                best_sim = sim
                best_idx = idx

        if best_idx >= 0:
            matched_b_indices.add(best_idx)
            common_items.append(
                {
                    "text_a": ua,
                    "text_b": units_b[best_idx],
                    "similarity": round(best_sim * 100, 1),
                }
            )
        else:
            only_in_a.append(ua)

    only_in_b = [u for idx, u in enumerate(units_b) if idx not in matched_b_indices]
    denom = max(1, min(len(units_a), len(units_b)))
    overlap_rate = round(min(100.0, len(common_items) * 100.0 / denom), 1) if (units_a and units_b) else 0.0

    return {
        "total_a": len(units_a),
        "total_b": len(units_b),
        "common_count": len(common_items),
        "overlap_rate": overlap_rate,
        "common_items": common_items,
        "only_in_a": only_in_a,
        "only_in_b": only_in_b,
    }
