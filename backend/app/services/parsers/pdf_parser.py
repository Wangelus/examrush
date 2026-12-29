"""PDF 文本提取器（基于 PyMuPDF / fitz）。

区分两种 PDF：
1. 文字版 PDF（Word/LaTeX 导出）：可直接抽出文字交给规则引擎；
2. 扫描版 PDF（如纸质教材拍照扫描）：几乎抽不出字符，标记 is_scanned=True，提示改用 AI 视觉识别。
"""
from dataclasses import dataclass

import pymupdf


@dataclass
class PdfExtractResult:
    text: str
    page_count: int
    is_scanned: bool


def extract_pdf_text(raw_bytes: bytes, max_pages: int = 80) -> PdfExtractResult:
    doc = pymupdf.open(stream=raw_bytes, filetype="pdf")
    try:
        total_pages = len(doc)
        pages_to_read = min(total_pages, max_pages)
        chunks: list[str] = []
        for idx in range(pages_to_read):
            page_text = doc[idx].get_text("text").strip()
            if page_text:
                chunks.append(page_text)
        full_text = "\n".join(chunks)
        # 平均每页有效字符少于 25 个，判定为扫描版 PDF
        non_ws = len("".join(full_text.split()))
        is_scanned = pages_to_read > 0 and (non_ws / pages_to_read) < 25
        return PdfExtractResult(text=full_text, page_count=total_pages, is_scanned=is_scanned)
    finally:
        doc.close()
