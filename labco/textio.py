"""Plain-text extraction for the document types LAB-CO tasks use.

Used by the validator (synthetic-data scan) and by analysis tools. This is not
the grader's extractor: lab-core uses pandoc for grading. Keep the two separate
so that validation never depends on grading internals.
"""

from __future__ import annotations

import email
from email import policy
from pathlib import Path

ALLOWED_DOCUMENT_SUFFIXES = {".docx", ".xlsx", ".eml", ".txt", ".md", ".pdf", ".pptx"}


def extract_text(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".docx":
        return _docx(path)
    if suffix == ".xlsx":
        return _xlsx(path)
    if suffix == ".eml":
        return _eml(path)
    if suffix in {".txt", ".md"}:
        return path.read_text(encoding="utf-8")
    return ""  # pdf/pptx: not scanned; the validator warns about it


def _docx(path: Path) -> str:
    import docx  # python-docx

    d = docx.Document(str(path))
    parts = [p.text for p in d.paragraphs]
    for table in d.tables:
        for row in table.rows:
            parts.append(" | ".join(cell.text for cell in row.cells))
    for section in d.sections:
        parts.extend(p.text for p in section.header.paragraphs)
        parts.extend(p.text for p in section.footer.paragraphs)
    return "\n".join(parts)


def _xlsx(path: Path) -> str:
    import openpyxl

    wb = openpyxl.load_workbook(str(path), read_only=True, data_only=False)
    parts = []
    for ws in wb.worksheets:
        parts.append(f"## {ws.title}")
        for row in ws.iter_rows(values_only=True):
            cells = ["" if v is None else str(v) for v in row]
            if any(cells):
                parts.append(" | ".join(cells))
    wb.close()
    return "\n".join(parts)


def _eml(path: Path) -> str:
    msg = email.message_from_bytes(path.read_bytes(), policy=policy.default)
    headers = "\n".join(f"{k}: {v}" for k, v in msg.items())
    body = msg.get_body(preferencelist=("plain", "html"))
    return headers + "\n\n" + (body.get_content() if body else "")
