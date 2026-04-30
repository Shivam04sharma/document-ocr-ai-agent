"""Path 2 — Scanned page text extraction via PyMuPDF."""

from typing import Any

import fitz


def extract_scanned(pdf_path: str, dpi: int) -> list[dict[str, Any]]:
    """
    Extract text directly from PDF pages via PyMuPDF.
    For scanned pages, text will be empty — vision fallback handles those.
    """
    doc = fitz.open(pdf_path)
    pages = []

    for i, page in enumerate(doc):
        text = page.get_text() or ""
        pages.append({"page_num": i + 1, "ocr_text": text.strip()})

    doc.close()
    return pages
