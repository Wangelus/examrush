"""中文考试题库规则解析引擎。

知识点：规则引擎 + 正则表达式
- 针对格式较规整的期末复习文档（如《操作系统单元测试复习整理.docx》或 Markdown 整理稿），
  不需要花钱调用大模型，直接用规则引擎毫秒级、零误差地拆成结构化题目。
- 支持识别：
  1. 大题分区标题（一、单选题 / 二、多选题 / 三、判断题 / 四、填空题 / 五、综合应用题·简答题·计算题）
  2. 题号开头（1. / 1． / 1、 / 1)），自动避开小题（1）与 Markdown 表格行
  3. 选项（A. / A． / A、，支持多行和同行多选项）
  4. 【答案】/答案：、【解析】/解析：、【思路】/【提示】、【说明】、【完整同步代码】等段落标记
"""
from dataclasses import dataclass, field
import re


@dataclass
class ParsedQuestion:
    number: str
    type: str  # single / multi / judge / blank / subjective
    stem: str
    options: list[str] = field(default_factory=list)
    answer: object = None
    explanation: str = ""
    hint: str = ""
    source_group: str = ""
    source_badge: str = ""
    chapter: str = ""


# 大题标题：如 "一、单选题（共20题...）"、"二、综合应用题"
SECTION_RE = re.compile(
    r"^(?:#{1,4}\s*)?(?:[一二三四五六七八九十]+|[0-9]+)\s*[、.．]\s*"
    r"(单选|单项选择|多选|多项选择|判断|是非|填空|简答|计算|综合应用|综合|论述|应用|算法|问答)"
)

# 章节标题：如 "第1章 操作系统引论"、"## 第一章 进程管理"
CHAPTER_RE = re.compile(r"^(?:#{1,3}\s*)?(第\s*[0-9一二三四五六七八九十]+\s*章[^\n]*)")

# 题目起始行：如 "1．一个进程..." / "21. （9分）..."（刻意不匹配 "(1)" / "（1）" 这类子问）
QUESTION_START_RE = re.compile(r"^(?:\*\*)?(\d{1,3})\s*[.．、)]\s*(.+)$")

# 选项起始行：如 "A．降低进程优先级" / "B. xxx"
OPTION_LINE_RE = re.compile(r"^([A-H])\s*[.．、)）]\s*(.+)$")

# 同行多选项拆分：如 "A. 10  B. 20  C. 30  D. 40"
INLINE_OPTION_SPLIT_RE = re.compile(r"(?=(?:^|\s)[A-H][.．、)）]\s*)")

# 字段标记行
ANSWER_RE = re.compile(r"^(?:【(?:参考)?答案】|(?:参考|标准|正确)?答案\s*[:：])\s*(.*)$")
EXPLANATION_RE = re.compile(r"^(?:【(?:详细)?解析】|(?:详细)?解析\s*[:：])\s*(.*)$")
HINT_RE = re.compile(r"^(?:【(?:思路|提示|思路点拨)】|(?:思路|提示)\s*[:：])\s*(.*)$")
NOTE_RE = re.compile(r"^(?:【说明】|说明\s*[:：]|【注意】|注意\s*[:：])\s*(.*)$")
EXTRA_ANSWER_RE = re.compile(r"^(?:【完整[^】]*】)\s*(.*)$")


def _section_to_type(keyword: str) -> str:
    if keyword in ("单选", "单项选择"):
        return "single"
    if keyword in ("多选", "多项选择"):
        return "multi"
    if keyword in ("判断", "是非"):
        return "judge"
    if keyword == "填空":
        return "blank"
    return "subjective"


def _normalize_judge_answer(text: str) -> bool | None:
    cleaned = text.strip().lower().strip("。.!！()（）[]【】")
    if cleaned in ("对", "正确", "是", "√", "t", "true", "yes", "y", "a"):
        return True
    if cleaned in ("错", "错误", "否", "×", "x", "f", "false", "no", "n", "b"):
        return False
    return None


def _extract_choice_letters(text: str) -> list[str]:
    # 只提取开头连续的选项字母（避免把解析里的英文单词当选项）
    head = text.strip().upper()
    m = re.match(r"^([A-H](?:[\s,，、/]*[A-H])*)", head)
    if not m:
        return []
    letters = re.findall(r"[A-H]", m.group(1))
    # 去重保序
    seen: set[str] = set()
    return [c for c in letters if not (c in seen or seen.add(c))]


def _split_inline_options(line: str) -> list[str]:
    """把 'A. xxx  B. yyy  C. zzz' 拆成多条选项；普通单选项原样返回。"""
    if not OPTION_LINE_RE.match(line):
        return []
    # 检测行内是否还有其他选项字母（前面带至少一个空格）
    parts = re.split(r"\s+(?=[B-H][.．、)）]\s*)", line)
    if len(parts) > 1 and all(OPTION_LINE_RE.match(p.strip()) for p in parts):
        return [p.strip() for p in parts]
    return [line.strip()]


def _finalize_question(
    raw: dict,
    source_group: str,
) -> ParsedQuestion:
    q_type: str | None = raw["section_type"]
    options: list[str] = raw["options"]
    raw_answer = "\n".join(raw["answer_lines"]).strip()
    explanation = "\n".join(raw["explanation_lines"]).strip()
    hint = "\n".join(raw["hint_lines"]).strip()
    stem = "\n".join(raw["stem_lines"]).strip()

    # 若题干中直接带了（√）或（×）且无单独答案行，尝试识别判断题
    inline_judge = None
    if not options and not raw_answer:
        jm = re.search(r"[（(]\s*([√×✓✗对错TF])\s*[）)]\s*$", stem)
        if jm:
            inline_judge = _normalize_judge_answer(jm.group(1))
            if inline_judge is not None:
                stem = stem[: jm.start()].strip()

    # 推断题型并规范化答案格式
    normalized_answer: object = raw_answer if raw_answer else None

    if options:
        letters = _extract_choice_letters(raw_answer)
        if q_type == "multi" or len(letters) > 1:
            q_type = "multi"
            normalized_answer = letters if letters else raw_answer
        else:
            q_type = "single"
            normalized_answer = letters[0] if letters else raw_answer
    elif q_type == "judge" or inline_judge is not None:
        q_type = "judge"
        parsed_bool = inline_judge if inline_judge is not None else _normalize_judge_answer(raw_answer)
        normalized_answer = parsed_bool if parsed_bool is not None else raw_answer
    elif q_type == "blank":
        # 填空题：支持分号分隔多空，统一格式为 [["空1答案"], ["空2答案"]]
        if raw_answer:
            parts = [p.strip() for p in re.split(r"[;；]", raw_answer) if p.strip()]
            normalized_answer = [[p] for p in parts]
        else:
            normalized_answer = []
    else:
        # 检查是否是无大题标题的判断题
        judge_guess = _normalize_judge_answer(raw_answer) if raw_answer and len(raw_answer) <= 4 else None
        if q_type is None and judge_guess is not None:
            q_type = "judge"
            normalized_answer = judge_guess
        else:
            q_type = q_type or "subjective"

    # 统一把选项前缀规范成 "A. 内容"
    clean_options: list[str] = []
    for opt in options:
        om = OPTION_LINE_RE.match(opt)
        if om:
            clean_options.append(f"{om.group(1)}. {om.group(2).strip()}")
        else:
            clean_options.append(opt)

    badge = f"{source_group} · 第{raw['number']}题" if source_group else f"第{raw['number']}题"
    return ParsedQuestion(
        number=raw["number"],
        type=q_type,
        stem=stem,
        options=clean_options,
        answer=normalized_answer,
        explanation=explanation,
        hint=hint,
        source_group=source_group,
        source_badge=badge,
        chapter=raw["chapter"],
    )


def parse_questions_from_text(text: str, source_group: str = "") -> list[ParsedQuestion]:
    """将整段文本（来自 .docx / .md / .txt / .pdf）解析为结构化题目列表。"""
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]

    questions: list[ParsedQuestion] = []
    current_section_type: str | None = None
    current_chapter: str = ""
    current: dict | None = None
    state = "stem"  # stem / options / answer / explanation / hint

    def flush():
        nonlocal current
        if current and current["stem_lines"]:
            questions.append(_finalize_question(current, source_group))
        current = None

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue

        # 1. 章节标题
        ch_m = CHAPTER_RE.match(line)
        if ch_m and not line.startswith("|"):
            flush()
            current_chapter = ch_m.group(1).strip()
            continue

        # 2. 大题分区标题（如 "一、单选题"、"二、综合应用题"）
        sec_m = SECTION_RE.match(line)
        if sec_m and not line.startswith("|"):
            flush()
            current_section_type = _section_to_type(sec_m.group(1))
            continue

        # 3. 题目开始（排除 Markdown 表格行和代码块内部）
        if not line.startswith("|"):
            q_m = QUESTION_START_RE.match(line)
            if q_m:
                num_str = q_m.group(1)
                rest = q_m.group(2).strip()
                # 防止在解析/答案区误把 "1. xxx" 小步骤当新题：
                # 只有在还没进入题内，或题号连续递增/在正常范围且不是代码/列表缩进时才开新题
                prev_num = int(current["number"]) if current else 0
                curr_num = int(num_str)
                is_likely_new_question = (
                    current is None
                    or state in ("answer", "explanation", "hint")
                    or (curr_num == prev_num + 1)
                    or (state == "options" and curr_num > prev_num)
                )
                # 如果正在【解析】里，且遇到 "1." 而前一道题号已经是 21，说明这只是解析里的第1点，不是第1题
                if current is not None and state in ("answer", "explanation", "hint") and curr_num < prev_num:
                    is_likely_new_question = False

                if is_likely_new_question:
                    flush()
                    current = {
                        "number": num_str,
                        "section_type": current_section_type,
                        "chapter": current_chapter,
                        "stem_lines": [rest],
                        "options": [],
                        "answer_lines": [],
                        "explanation_lines": [],
                        "hint_lines": [],
                    }
                    state = "stem"
                    continue

        if current is None:
            # 跳过封面、标题、答案速查表等非题目内容
            continue

        # 4. 字段标记切换
        ans_m = ANSWER_RE.match(line)
        if ans_m:
            state = "answer"
            if ans_m.group(1).strip():
                current["answer_lines"].append(ans_m.group(1).strip())
            continue

        extra_ans_m = EXTRA_ANSWER_RE.match(line)
        if extra_ans_m:
            state = "answer"
            current["answer_lines"].append(line)
            continue

        exp_m = EXPLANATION_RE.match(line)
        if exp_m:
            state = "explanation"
            if exp_m.group(1).strip():
                current["explanation_lines"].append(exp_m.group(1).strip())
            continue

        note_m = NOTE_RE.match(line)
        if note_m:
            state = "explanation"
            current["explanation_lines"].append(line)
            continue

        hint_m = HINT_RE.match(line)
        if hint_m:
            state = "hint"
            if hint_m.group(1).strip():
                current["hint_lines"].append(hint_m.group(1).strip())
            continue

        # 5. 选项行（仅在题干或选项区识别，避免误判解析里以 "A." 开头的内容）
        if state in ("stem", "options") and OPTION_LINE_RE.match(line):
            opts = _split_inline_options(line)
            current["options"].extend(opts)
            state = "options"
            continue

        # 6. 归属到当前状态的续行（包含题干里的子问、表格、代码段等）
        if state == "stem":
            current["stem_lines"].append(line)
        elif state == "options" and current["options"]:
            current["options"][-1] = f"{current['options'][-1]} {line}"
        elif state == "answer":
            current["answer_lines"].append(raw_line)  # 保留代码缩进
        elif state == "explanation":
            current["explanation_lines"].append(line)
        elif state == "hint":
            current["hint_lines"].append(line)

    flush()
    return questions
