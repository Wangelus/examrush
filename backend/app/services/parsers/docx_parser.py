"""Word (.docx) 文本提取器。

特点：按文档原始顺序同时遍历段落（Paragraph）与表格（Table）。
- 普通 python-docx 写法 `doc.paragraphs` 会把表格漏掉，导致操作系统里的分区表、进程调度表、LRU 表全部丢失；
- 这里直接遍历 Word XML 的 body 子节点，把表格转成标准 Markdown 表格保留在题目原位置。
"""
from io import BytesIO

from docx import Document
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table
from docx.text.paragraph import Paragraph


def _table_to_markdown(table: Table) -> str:
    rows: list[list[str]] = []
    for row in table.rows:
        cells = [" ".join(cell.text.split()) for cell in row.cells]
        if any(cells):
            rows.append(cells)
    if not rows:
        return ""

    col_count = max(len(r) for r in rows)
    normalized = [r + [""] * (col_count - len(r)) for r in rows]
    lines = [
        "| " + " | ".join(normalized[0]) + " |",
        "| " + " | ".join(["---"] * col_count) + " |",
    ]
    for r in normalized[1:]:
        lines.append("| " + " | ".join(r) + " |")
    return "\n".join(lines)


def extract_docx_text(raw_bytes: bytes) -> str:
    """将 .docx 字节流按原有顺序提取为带 Markdown 表格的纯文本。"""
    doc = Document(BytesIO(raw_bytes))
    blocks: list[str] = []

    for child in doc.element.body.iterchildren():
        if isinstance(child, CT_P):
            text = Paragraph(child, doc).text.strip()
            if text:
                blocks.append(text)
        elif isinstance(child, CT_Tbl):
            md_table = _table_to_markdown(Table(child, doc))
            if md_table:
                blocks.append(md_table)

    return "\n".join(blocks)
