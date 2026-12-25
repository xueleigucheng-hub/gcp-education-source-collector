"""Extract text one page at a time without executing document actions."""
from io import BytesIO

from pypdf import PdfReader


def read_pages(data, limit=80):
    if not data.startswith(b"%PDF-"):
        raise ValueError("文件没有 PDF 标识")
    document = PdfReader(BytesIO(data))
    if document.is_encrypted:
        raise ValueError("PDF 已加密")
    count = len(document.pages)
    pages = [(i + 1, document.pages[i].extract_text() or "") for i in range(min(limit, count))]
    if not any(text.strip() for _, text in pages):
        raise ValueError("PDF 无可提取文本，需人工核对或 OCR")
    notes = []
    if count > limit:
        notes.append(f"仅解析前 {limit}/{count} 页")
    blank = [str(i) for i, text in pages if not text.strip()]
    if blank:
        notes.append("无文本页 " + ", ".join(blank))
    return pages, notes
