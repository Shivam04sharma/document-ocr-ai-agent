"""Pydantic models for document extraction."""

from typing import Any

from pydantic import BaseModel


class PageResult(BaseModel):
    page_num: int
    text: str
    tables: list[dict[str, Any]]


class FileResult(BaseModel):
    filename: str
    status: str
    pages: list[PageResult] = []
    error: str | None = None


class ExtractionResponse(BaseModel):
    job_id: str
    files: list[FileResult]
    total_time_seconds: float
