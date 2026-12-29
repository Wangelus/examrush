"""多格式资料解析模块。

设计思路（策略模式 / 管道模式）：
- 不同文件格式先由各自的提取器转成统一的纯文本（含 Markdown 表格）：
  - .docx → docx_parser
  - .pdf  → pdf_parser
  - .md / .txt → 直接 UTF-8 解码
- 再交给 rule_engine 按题型、题号、选项、答案、解析规则拆成结构化的 ParsedQuestion 列表。
"""
from .docx_parser import extract_docx_text
from .pdf_parser import PdfExtractResult, extract_pdf_text
from .rule_engine import ParsedQuestion, parse_questions_from_text
from .skill_html_parser import SkillHtmlParsedItem, parse_skill_html

__all__ = [
    "ParsedQuestion",
    "PdfExtractResult",
    "SkillHtmlParsedItem",
    "extract_docx_text",
    "extract_pdf_text",
    "parse_questions_from_text",
    "parse_skill_html",
]
