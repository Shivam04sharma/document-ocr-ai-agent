from schemas.response import PageResult


def merge_pages(
    digital_pages: list[dict],
    scanned_pages: list[dict],
    vision_pages: list[dict],
    vision_threshold: int,
) -> list[PageResult]:
    scanned_map = {p["page_num"]: p for p in scanned_pages}
    vision_map = {p["page_num"]: p for p in vision_pages}

    results = []
    for dp in digital_pages:
        page_num = dp["page_num"]
        sp = scanned_map.get(page_num, {})
        vp = vision_map.get(page_num, {})
        images = vp.get("images", [])

        if dp["image_heavy"]:
            text = dp.get("vision_text") or sp.get("ocr_text") or dp["text"]
        else:
            text = _merge_text_and_images(dp["text_y_blocks"], images, sp.get("ocr_text", ""))

        results.append(PageResult(page_num=page_num, text=text, tables=dp["tables"]))

    return results


def _merge_text_and_images(text_blocks: list[dict], images: list[dict], ocr_text: str) -> str:
    elements: list[tuple[float, str]] = []

    for block in text_blocks:
        elements.append((block["y"], block["text"]))
    for img in images:
        elements.append((img["position_y"], f"[Figure: {img['description']}]"))

    elements.sort(key=lambda x: x[0])
    merged = " ".join(e[1] for e in elements).strip()
    return merged if merged else ocr_text
