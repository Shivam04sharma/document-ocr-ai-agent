"""Path 3 — Embedded image extraction via pymupdf + Vertex AI Vision."""

import asyncio
import time
from typing import Any

import fitz
import structlog
from config import settings
from google import genai
from google.genai import types
from google.oauth2 import service_account

logger = structlog.get_logger()

_IMAGE_PROMPT = (
    "Describe everything visible in this image: charts (type, labels, values), "
    "diagrams (components, relationships), tables (all rows/columns), photos. "
    "Output plain text only."
)

_PAGE_PROMPT = (
    "Extract ALL text visible on this page preserving structure. "
    "Also describe any charts, diagrams, or images. Output plain text only."
)

_OCR_PROMPT = (
    "Extract ALL text visible in this image exactly as it appears. "
    "Preserve formatting, line breaks, and structure. "
    "Output only the extracted text, nothing else."
)

_client: genai.Client | None = None


def _get_client() -> genai.Client:
    global _client
    if _client is not None:
        return _client
    private_key = settings.gcp_private_key.replace("\\n", "\n")
    credentials = service_account.Credentials.from_service_account_info(
        {
            "type": "service_account",
            "project_id": settings.vertex_ai_project_id,
            "private_key_id": settings.gcp_private_key_id,
            "private_key": private_key,
            "client_email": settings.gcp_client_email,
            "client_id": settings.gcp_client_id,
            "token_uri": "https://oauth2.googleapis.com/token",
        },
        scopes=["https://www.googleapis.com/auth/cloud-platform"],
    )
    _client = genai.Client(
        vertexai=True,
        project=settings.vertex_ai_project_id,
        location=settings.vertex_ai_location,
        credentials=credentials,
    )
    return _client


async def _invoke(image_bytes: bytes, prompt: str) -> dict[str, Any]:
    start = time.time()
    try:
        client = _get_client()
        response = await asyncio.to_thread(
            client.models.generate_content,
            model=settings.gemini_model,
            contents=[
                types.Part.from_bytes(data=image_bytes, mime_type="image/png"),
                prompt,
            ],
        )
        result_text = response.text.strip() if response.text else ""
        out: dict[str, Any] = {
            "result": result_text,
            "confidence": "high",
            "response_time": round(time.time() - start, 3),
        }
        if hasattr(response, "usage_metadata") and response.usage_metadata:
            u = response.usage_metadata
            out["input_tokens"] = u.prompt_token_count
            out["output_tokens"] = u.candidates_token_count
            out["total_tokens"] = u.total_token_count
        return out
    except Exception as e:
        logger.error("vision_call_failed", error=str(e))
        return {
            "result": None,
            "confidence": "error",
            "response_time": round(time.time() - start, 3),
            "error": str(e),
        }


async def _call_vision(image_bytes: bytes, prompt: str) -> dict[str, Any]:
    try:
        from langfuse_config import trace_llm

        @trace_llm(name="Vision Extraction", model_name=settings.gemini_model)
        async def _traced(image_bytes: bytes, prompt: str) -> dict[str, Any]:
            return await _invoke(image_bytes, prompt)

        return await _traced(image_bytes=image_bytes, prompt=prompt)
    except ImportError:
        return await _invoke(image_bytes, prompt)


# ── Sync helpers (run in threadpool) ─────────────────────────────────────────


def _extract_all_images_sync(
    pdf_path: str, min_width: int, min_height: int, skip_pages: set[int] | None = None
) -> list[tuple[int, float, bytes]]:
    """Extract all embedded image bytes.

    Skip image-heavy pages — full page vision handles those.
    """
    doc = fitz.open(pdf_path)
    skip = skip_pages or set()
    items: list[tuple[int, float, bytes]] = []
    seen_xrefs: set[int] = set()
    for page_num, page in enumerate(doc):
        if (page_num + 1) in skip:
            continue
        for img in page.get_images(full=True):
            xref = img[0]
            if xref in seen_xrefs:
                continue
            seen_xrefs.add(xref)
            img_data = doc.extract_image(xref)
            if img_data["width"] < min_width or img_data["height"] < min_height:
                continue
            bbox = page.get_image_bbox(img)
            items.append((page_num + 1, float(bbox.y0) if bbox else 0.0, img_data["image"]))
    doc.close()
    logger.info("images_extracted", count=len(items))
    return items


def _render_pages_sync(pdf_path: str, page_nums: list[int], dpi: int) -> list[tuple[int, bytes]]:
    """Render multiple pages to PNG bytes — sync, one fitz.open."""
    doc = fitz.open(pdf_path)
    mat = fitz.Matrix(dpi / 72, dpi / 72)
    rendered = []
    for pn in page_nums:
        pix = doc[pn - 1].get_pixmap(matrix=mat)
        rendered.append((pn, pix.tobytes("png")))
    doc.close()
    logger.info("pages_rendered", count=len(page_nums), pages=page_nums)
    return rendered


# ── Public API ────────────────────────────────────────────────────────────────


async def extract_images(pdf_path: str, min_width: int, min_height: int) -> list[dict[str, Any]]:
    """Extract + describe ALL embedded images in parallel."""
    items = await asyncio.to_thread(_extract_all_images_sync, pdf_path, min_width, min_height)
    if not items:
        return []

    results = await asyncio.gather(
        *[_call_vision(img_bytes, _IMAGE_PROMPT) for _, _, img_bytes in items]
    )

    pages_dict: dict[int, list[dict]] = {}
    for (page_num, pos_y, _), result in zip(items, results):
        if result.get("result"):
            pages_dict.setdefault(page_num, []).append(
                {"position_y": pos_y, "description": result["result"]}
            )
    return [{"page_num": pn, "images": imgs} for pn, imgs in pages_dict.items()]


async def extract_full_pages(pdf_path: str, page_nums: list[int], dpi: int) -> dict[int, str]:
    """Render ALL heavy pages at once then send ALL to Vertex AI in parallel."""
    rendered = await asyncio.to_thread(_render_pages_sync, pdf_path, page_nums, dpi)
    results = await asyncio.gather(
        *[_call_vision(img_bytes, _PAGE_PROMPT) for _, img_bytes in rendered]
    )
    return {pn: (r.get("result") or "") for (pn, _), r in zip(rendered, results)}
