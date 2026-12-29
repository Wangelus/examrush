"""自动判分引擎（支持单选、多选、判断、填空容错、主观题自评）。

知识点：为什么要把判分逻辑单独放进 services/grader.py？
- 练习模式的逐题判分、模拟考试的整卷批改、以及之后的自动化测试都要复用同一套判分规则；
- 抽成无状态纯函数（只依赖输入参数，不碰数据库），极其容易写单元测试覆盖边界情况。
"""
import re
from typing import Any


def _norm_text(value: Any) -> str:
    """填空题容错归一化：去首尾空白、全角转半角、合并连续空格、转小写。"""
    s = str(value or "").strip()
    # 全角 ASCII 字符（！到～）转半角
    chars: list[str] = []
    for ch in s:
        code = ord(ch)
        if code == 0x3000:
            chars.append(" ")
        elif 0xFF01 <= code <= 0xFF5E:
            chars.append(chr(code - 0xFEE0))
        else:
            chars.append(ch)
    s = "".join(chars)
    s = re.sub(r"\s+", " ", s).strip().lower()
    return s


def _norm_bool(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    s = _norm_text(value)
    if s in ("true", "1", "t", "yes", "y", "对", "正确", "√", "✓", "是"):
        return True
    if s in ("false", "0", "f", "no", "n", "错", "错误", "×", "✗", "x", "否"):
        return False
    return None


def _norm_letters(value: Any) -> list[str]:
    if isinstance(value, list):
        raw = "".join(str(x) for x in value)
    else:
        raw = str(value or "")
    letters = re.findall(r"[A-H]", raw.upper())
    return sorted(set(letters))


def grade_answer(q_type: str, expected: Any, user_answer: Any) -> bool | None:
    """对单道题进行自动判分。

    返回值：
    - True  : 判对
    - False : 判错
    - None  : 主观题或题目未配置标准答案，需要学生自评
    """
    if q_type == "subjective" or expected is None or expected == "":
        return None

    if user_answer is None or user_answer == "" or user_answer == []:
        return False

    if q_type == "single":
        exp = _norm_letters(expected)
        usr = _norm_letters(user_answer)
        return bool(exp) and exp == usr

    if q_type == "multi":
        exp = _norm_letters(expected)
        usr = _norm_letters(user_answer)
        return bool(exp) and exp == usr

    if q_type == "judge":
        exp_b = _norm_bool(expected)
        usr_b = _norm_bool(user_answer)
        if exp_b is None:
            return None
        return usr_b is not None and exp_b == usr_b

    if q_type == "blank":
        # 标准答案格式支持：[["答案1", "等价答案"], ["第二空"]] 或 ["答案1", "答案2"] 或 "答案1"
        if isinstance(expected, list):
            slots = [slot if isinstance(slot, list) else [slot] for slot in expected]
        else:
            slots = [[str(expected)]]

        if isinstance(user_answer, list):
            user_slots = [str(x) for x in user_answer]
        else:
            user_slots = [str(user_answer)]

        if len(user_slots) != len(slots):
            return False

        for exp_choices, usr_val in zip(slots, user_slots):
            norm_usr = _norm_text(usr_val)
            valid_norms = {_norm_text(c) for c in exp_choices if str(c).strip()}
            if not norm_usr or norm_usr not in valid_norms:
                return False
        return True

    return None
