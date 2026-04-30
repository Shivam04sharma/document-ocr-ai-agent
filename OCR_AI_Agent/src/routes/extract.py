"""POST /extract — document extraction endpoint."""

import asyncio
import time
import uuid
from typing import Annotated

import structlog
from config import settings
from extractors.digital import extract_digital
from extractors.scanned import extract_scanned
from extractors.vision import extract_full_pages, extract_images
from fastapi import APIRouter, File, UploadFile
from merger.merge import merge_pages
from schemas.response import ExtractionResponse, FileResult, PageResult
from utils.file_handler import FileType, cleanup, detect_file_type, save_temp

logger = structlog.get_logger()
router = APIRouter()


async def _process_pdf(path: str, filename: str) -> FileResult:
    t0 = time.time()

    # 3 paths fully parallel
    digital_pages, scanned_pages, vision_pages = await asyncio.gather(
        asyncio.to_thread(extract_digital, path, settings.ocr_page_vision_threshold),
        asyncio.to_thread(extract_scanned, path, settings.ocr_pdf_dpi),
        extract_images(path, settings.ocr_image_min_width, settings.ocr_image_min_height),
    )
    logger.info("paths_done", filename=filename, elapsed=round(time.time() - t0, 2))

    heavy_page_nums = [dp["page_num"] for dp in digital_pages if dp["image_heavy"]]
    logger.info("page_stats", total=len(digital_pages), heavy=len(heavy_page_nums))

    if heavy_page_nums:
        t1 = time.time()
        # Heavy pages: send full page to Vertex AI — skip their embedded images (duplicate)
        heavy_set = set(heavy_page_nums)
        vision_pages = [vp for vp in vision_pages if vp["page_num"] not in heavy_set]

        page_map = await extract_full_pages(path, heavy_page_nums, settings.ocr_pdf_dpi)
        logger.info("heavy_pages_done", elapsed=round(time.time() - t1, 2))
        for dp in digital_pages:
            if dp["page_num"] in page_map:
                dp["vision_text"] = page_map[dp["page_num"]]

    pages = merge_pages(
        digital_pages, scanned_pages, vision_pages, settings.ocr_page_vision_threshold
    )
    return FileResult(filename=filename, status="success", pages=pages)


async def _process_image(path: str, filename: str) -> FileResult:
    import aiofiles  # type: ignore[import-untyped]
    from extractors.vision import _OCR_PROMPT, _call_vision

    async with aiofiles.open(path, "rb") as f:
        img_bytes = await f.read()

    result = await _call_vision(img_bytes, _OCR_PROMPT)
    pages = [PageResult(page_num=1, text=result.get("result") or "", tables=[])]
    return FileResult(filename=filename, status="success", pages=pages)


async def _process_txt(path: str, filename: str) -> FileResult:
    import aiofiles  # type: ignore[import-untyped]

    async with aiofiles.open(path, errors="ignore") as f:
        text = await f.read()

    pages = [PageResult(page_num=1, text=text.strip(), tables=[])]
    return FileResult(filename=filename, status="success", pages=pages)


async def _process_docx(path: str, filename: str) -> FileResult:
    import docx

    doc = docx.Document(path)
    text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
    pages = [PageResult(page_num=1, text=text, tables=[])]
    return FileResult(filename=filename, status="success", pages=pages)


async def _handle_file(upload: UploadFile) -> FileResult:
    file_type = detect_file_type(upload)
    if file_type == FileType.UNSUPPORTED:
        return FileResult(
            filename=upload.filename or "unknown", status="failed", error="Unsupported file type"
        )

    path = await save_temp(upload)
    try:
        if file_type == FileType.PDF:
            result = await _process_pdf(path, upload.filename or "file.pdf")
        elif file_type == FileType.IMAGE:
            result = await _process_image(path, upload.filename or "image")
        elif file_type == FileType.TXT:
            result = await _process_txt(path, upload.filename or "file.txt")
        elif file_type == FileType.DOCX:
            result = await _process_docx(path, upload.filename or "file.docx")
        else:
            return FileResult(
                filename=upload.filename or "unknown",
                status="failed",
                error="Unsupported file type",
            )

        return result
    except Exception as e:
        logger.error("file_processing_failed", filename=upload.filename, error=str(e))
        return FileResult(filename=upload.filename or "unknown", status="failed", error=str(e))
    finally:
        cleanup(path)


@router.post(
    "/extract",
    response_model=ExtractionResponse,
    openapi_extra={
        "requestBody": {
            "content": {
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "required": ["files"],
                        "properties": {
                            "files": {
                                "type": "array",
                                "items": {"type": "string", "format": "binary"},
                                "description": "Upload one or more files (PDF, DOCX, TXT, PNG, JPEG)",  # noqa: E501
                            }
                        },
                    }
                }
            }
        }
    },
)
async def extract(
    files: Annotated[
        list[UploadFile],
        File(description="Upload one or more files (PDF, DOCX, TXT, PNG, JPEG)"),
    ],
):
    start = time.time()
    results = await asyncio.gather(*[_handle_file(f) for f in files])
    return ExtractionResponse(
        job_id=str(uuid.uuid4()),
        files=list(results),
        total_time_seconds=round(time.time() - start, 3),
    )
