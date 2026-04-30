"""Path 1 — Digital text + table extraction via pdfplumber and camelot."""

from typing import Any

import pdfplumber


def extract_digital(pdf_path: str, vision_threshold: int) -> list[dict[str, Any]]:
    """
    Extract text blocks and tables from a digital PDF.
    Returns list of page dicts with text, tables, and image_heavy flag.
    """
    pages = []
    with pdfplumber.open(pdf_path) as pdf:
        for i, page in enumerate(pdf.pages):
            text = page.extract_text() or ""
            tables = _extract_tables(page)
            pages.append(
                {
                    "page_num": i + 1,
                    "text": text,
                    "text_y_blocks": _extract_text_blocks(page),
                    "tables": tables,
                    "image_heavy": len(text.strip()) < vision_threshold,
                }
            )
    return pages


def _extract_text_blocks(page) -> list[dict[str, Any]]:
    blocks = []
    for word in page.extract_words() or []:
        blocks.append({"text": word["text"], "y": word["top"]})
    return blocks


def _extract_tables(page) -> list[dict[str, Any]]:
    results = []
    for table in page.extract_tables() or []:
        if not table:
            continue
        headers = [str(h or "") for h in table[0]]
        rows = []
        for row in table[1:]:
            rows.append({headers[j]: str(cell or "") for j, cell in enumerate(row)})
        results.append({"headers": headers, "rows": rows})
    return results
