"""Skill 单文件 HTML 题库解析器（安全无 eval 解析 const QUESTIONS = [...]）。

安全知识点：为什么不用 JS 引擎直接 eval 上传的 HTML？
- 用户上传的 HTML 是不可信文件，如果直接 eval 里面的脚本，恶意代码会拿到服务器权限（RCE 漏洞）；
- 这里用纯 Python 词法扫描器（Lexer）+ 递归下降解析器（Recursive Descent Parser），
  只解析字面量（数组、对象、单/双引号字符串、反引号模板字符串、数字、布尔、null）并自动跳过注释，
  既能 100% 兼容你用 Skill 生成的 9.html（145 题），又能兼容标准 JSON，绝对安全。
"""
from dataclasses import dataclass
import re
from typing import Any

from .rule_engine import ParsedQuestion


class _JSParseError(ValueError):
    pass


class _JSLiteralParser:
    """安全的 JS 字面量（非代码执行）解析器，支持单引号、反引号、无引号键名、尾逗号与注释。"""

    def __init__(self, src: str):
        self.src = src
        self.n = len(src)
        self.i = 0

    def _skip_ws_and_comments(self) -> None:
        while self.i < self.n:
            ch = self.src[self.i]
            if ch in " \t\r\n":
                self.i += 1
            elif ch == "/" and self.i + 1 < self.n and self.src[self.i + 1] == "/":
                self.i += 2
                while self.i < self.n and self.src[self.i] != "\n":
                    self.i += 1
            elif ch == "/" and self.i + 1 < self.n and self.src[self.i + 1] == "*":
                self.i += 2
                end = self.src.find("*/", self.i)
                self.i = self.n if end == -1 else end + 2
            else:
                break

    def parse(self) -> Any:
        self._skip_ws_and_comments()
        val = self._parse_value()
        return val

    def _parse_value(self) -> Any:
        self._skip_ws_and_comments()
        if self.i >= self.n:
            raise _JSParseError("意外的文件结束")
        ch = self.src[self.i]
        if ch == "[":
            return self._parse_array()
        if ch == "{":
            return self._parse_object()
        if ch in ('"', "'", "`"):
            return self._parse_string(ch)
        if ch in "-0123456789":
            return self._parse_number()
        if self.src.startswith("true", self.i):
            self.i += 4
            return True
        if self.src.startswith("false", self.i):
            self.i += 5
            return False
        if self.src.startswith("null", self.i):
            self.i += 4
            return None
        if self.src.startswith("undefined", self.i):
            self.i += 9
            return None
        raise _JSParseError(f"位置 {self.i} 遇到不支持的 JS 语法片段：{self.src[self.i:self.i+24]!r}")

    def _parse_array(self) -> list[Any]:
        self.i += 1  # skip '['
        arr: list[Any] = []
        while True:
            self._skip_ws_and_comments()
            if self.i >= self.n:
                raise _JSParseError("数组未闭合")
            if self.src[self.i] == "]":
                self.i += 1
                return arr
            arr.append(self._parse_value())
            self._skip_ws_and_comments()
            if self.i < self.n and self.src[self.i] == ",":
                self.i += 1
            elif self.i < self.n and self.src[self.i] == "]":
                self.i += 1
                return arr
            else:
                raise _JSParseError(f"数组缺少逗号或右括号，位置 {self.i}")

    def _parse_object(self) -> dict[str, Any]:
        self.i += 1  # skip '{'
        obj: dict[str, Any] = {}
        while True:
            self._skip_ws_and_comments()
            if self.i >= self.n:
                raise _JSParseError("对象未闭合")
            if self.src[self.i] == "}":
                self.i += 1
                return obj
            key = self._parse_key()
            self._skip_ws_and_comments()
            if self.i >= self.n or self.src[self.i] != ":":
                raise _JSParseError(f"对象键 {key!r} 后缺少冒号")
            self.i += 1
            val = self._parse_value()
            obj[key] = val
            self._skip_ws_and_comments()
            if self.i < self.n and self.src[self.i] == ",":
                self.i += 1
            elif self.i < self.n and self.src[self.i] == "}":
                self.i += 1
                return obj
            else:
                raise _JSParseError(f"对象缺少逗号或右花括号，位置 {self.i}")

    def _parse_key(self) -> str:
        self._skip_ws_and_comments()
        ch = self.src[self.i]
        if ch in ('"', "'", "`"):
            return self._parse_string(ch)
        start = self.i
        while self.i < self.n and (self.src[self.i].isalnum() or self.src[self.i] in "_$"):
            self.i += 1
        if self.i == start:
            raise _JSParseError(f"非法的对象键，位置 {self.i}")
        return self.src[start : self.i]

    def _parse_string(self, quote: str) -> str:
        self.i += 1  # skip opening quote
        chars: list[str] = []
        escapes = {"n": "\n", "r": "\r", "t": "\t", "\\": "\\", "'": "'", '"': '"', "`": "`", "/": "/"}
        while self.i < self.n:
            ch = self.src[self.i]
            if ch == quote:
                self.i += 1
                return "".join(chars)
            if ch == "\\":
                self.i += 1
                if self.i >= self.n:
                    break
                nxt = self.src[self.i]
                if nxt == "u" and self.i + 4 < self.n:
                    hex_str = self.src[self.i + 1 : self.i + 5]
                    try:
                        chars.append(chr(int(hex_str, 16)))
                        self.i += 5
                        continue
                    except ValueError:
                        pass
                chars.append(escapes.get(nxt, nxt))
                self.i += 1
            else:
                chars.append(ch)
                self.i += 1
        raise _JSParseError("字符串未闭合")

    def _parse_number(self) -> int | float:
        m = re.match(r"-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?", self.src[self.i :])
        if not m:
            raise _JSParseError(f"非法数字，位置 {self.i}")
        raw = m.group(0)
        self.i += len(raw)
        return float(raw) if ("." in raw or "e" in raw or "E" in raw) else int(raw)


def _map_type(raw_type: str, answer: Any, options: list[str]) -> str:
    t = (raw_type or "").strip().lower()
    if t in ("single", "choice"):
        if isinstance(answer, list) and len(answer) > 1:
            return "multi"
        return "single" if options else "subjective"
    if t in ("multi", "multiple"):
        return "multi"
    if t in ("judge", "tf", "boolean", "truefalse"):
        return "judge"
    if t in ("blank", "fill", "cloze"):
        return "blank"
    return "subjective"


@dataclass
class SkillHtmlParsedItem:
    question: ParsedQuestion
    origin: str = "original"
    difficulty: int = 2


def parse_skill_html(html_text: str, fallback_source_group: str = "") -> list[SkillHtmlParsedItem]:
    """从 Skill 或 ExamRush 导出的单文件 HTML 中安全抽取 QUESTIONS 数组。"""
    m = re.search(r"(?:const|let|var)\s+QUESTIONS\s*=\s*\[", html_text)
    if not m:
        raise ValueError("未在 HTML 文件中找到 `const QUESTIONS = [...]` 题目数组")

    array_start = m.end() - 1  # 指向 '['
    raw_items = _JSLiteralParser(html_text[array_start:]).parse()
    if not isinstance(raw_items, list):
        raise ValueError("QUESTIONS 不是有效的数组结构")

    results: list[SkillHtmlParsedItem] = []
    for idx, item in enumerate(raw_items, start=1):
        if not isinstance(item, dict):
            continue
        stem = str(item.get("stem") or "").strip()
        if not stem:
            continue

        options = [str(o).strip() for o in (item.get("options") or []) if str(o).strip()]
        raw_answer = item.get("answer")
        q_type = _map_type(str(item.get("type") or ""), raw_answer, options)

        # 兼容填空题的 acceptableAnswers 字段
        if q_type == "blank":
            acc = item.get("acceptableAnswers")
            if isinstance(acc, list) and acc:
                raw_answer = [slot if isinstance(slot, list) else [str(slot)] for slot in acc]
            elif isinstance(raw_answer, str) and raw_answer.strip():
                raw_answer = [[raw_answer.strip()]]
            elif isinstance(raw_answer, list):
                raw_answer = [slot if isinstance(slot, list) else [str(slot)] for slot in raw_answer]
            elif not raw_answer and isinstance(item.get("blanks"), list):
                raw_answer = []

        source_group = str(
            item.get("sourceGroup") or item.get("sourceLabel") or fallback_source_group or "Skill 导入"
        ).strip()
        num_label = str(item.get("numLabel") or item.get("id") or f"第{idx}题").strip()
        source_badge = str(item.get("sourceBadge") or f"{source_group} · {num_label}").strip()
        chapter = str(item.get("chapterId") or item.get("chapter") or "").strip()
        hint = str(item.get("hint") or "").strip()
        explanation = str(item.get("explanation") or "").strip()

        cat = str(item.get("sourceCategory") or item.get("source") or item.get("origin") or "").lower()
        origin = "ai_variant" if "variant" in cat else "original"
        diff = item.get("difficulty")
        difficulty = int(diff) if isinstance(diff, int) and 1 <= diff <= 3 else 2

        pq = ParsedQuestion(
            number=str(idx),
            type=q_type,
            stem=stem,
            options=options,
            answer=raw_answer,
            explanation=explanation,
            hint=hint,
            source_group=source_group,
            source_badge=source_badge,
            chapter=chapter,
        )
        results.append(SkillHtmlParsedItem(question=pq, origin=origin, difficulty=difficulty))

    return results
