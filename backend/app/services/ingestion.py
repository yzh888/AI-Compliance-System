"""
Shared ingestion service: turns an uploaded file into plain text (Stage 1: "the shared
ingestion service supplies readable text; scanned documents must be converted first").
"""

from __future__ import annotations

import io
import re
import zipfile
from html import unescape


class UnreadableDocument(Exception):
    pass


def extract_text(filename: str, data: bytes) -> str:
    name = filename.lower()
    if name.endswith((".txt", ".md")):
        text = data.decode("utf-8", errors="replace")
    elif name.endswith(".docx"):
        text = _docx_text(data)
    elif name.endswith(".pdf"):
        text = _pdf_text(data)
    else:
        raise UnreadableDocument("supported formats are .txt, .md, .docx and .pdf")
    text = text.replace("\r\n", "\n").strip()
    if len(text) < 50:
        raise UnreadableDocument("no readable text found (scanned PDFs need OCR first)")
    return text


def _docx_text(data: bytes) -> str:
    try:
        xml = zipfile.ZipFile(io.BytesIO(data)).read("word/document.xml").decode("utf-8")
    except (zipfile.BadZipFile, KeyError) as exc:
        raise UnreadableDocument("not a valid .docx file") from exc
    paragraphs = re.findall(r"<w:p[ >].*?</w:p>", xml, re.S)
    return "\n".join(unescape("".join(re.findall(r"<w:t[^>]*>(.*?)</w:t>", p, re.S))) for p in paragraphs)


def _pdf_text(data: bytes) -> str:
    try:
        from pypdf import PdfReader
        return "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages)
    except Exception as exc:  # pypdf raises several error types for broken files
        raise UnreadableDocument(f"could not read PDF ({exc})") from exc
