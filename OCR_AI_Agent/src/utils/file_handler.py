"""File type detection and temp file utilities."""

import os
import tempfile
from enum import StrEnum
from pathlib import Path

from fastapi import UploadFile


class FileType(StrEnum):
    PDF = "pdf"
    DOCX = "docx"
    TXT = "txt"
    IMAGE = "image"
    UNSUPPORTED = "unsupported"


_SUPPORTED = {
    "application/pdf": FileType.PDF,
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": FileType.DOCX,
    "text/plain": FileType.TXT,
    "image/jpeg": FileType.IMAGE,
    "image/png": FileType.IMAGE,
    "image/tiff": FileType.IMAGE,
    "image/bmp": FileType.IMAGE,
    "image/webp": FileType.IMAGE,
}

_EXT_MAP = {
    ".pdf": FileType.PDF,
    ".docx": FileType.DOCX,
    ".txt": FileType.TXT,
    ".jpg": FileType.IMAGE,
    ".jpeg": FileType.IMAGE,
    ".png": FileType.IMAGE,
    ".tiff": FileType.IMAGE,
    ".tif": FileType.IMAGE,
    ".bmp": FileType.IMAGE,
    ".webp": FileType.IMAGE,
}


def detect_file_type(upload: UploadFile) -> FileType:
    if upload.content_type and upload.content_type in _SUPPORTED:
        return _SUPPORTED[upload.content_type]
    ext = Path(Path(upload.filename or "").name).suffix.lower()
    return _EXT_MAP.get(ext, FileType.UNSUPPORTED)


async def save_temp(upload: UploadFile) -> str:
    # Use only the extension from filename — never the full path (path traversal prevention)
    raw_suffix = Path(Path(upload.filename or "file").name).suffix
    suffix = raw_suffix if raw_suffix in {e for e in _EXT_MAP} else ""
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        content = await upload.read()
        tmp.write(content)
        return tmp.name


def cleanup(path: str) -> None:
    try:
        os.unlink(path)
    except OSError:
        pass
