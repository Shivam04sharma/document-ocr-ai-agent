"""Local config — all values injected from .env.local, zero hardcoding."""

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class LocalSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(Path(__file__).resolve().parents[2] / ".env.local"),
        extra="ignore",
    )

    env: str
    service_name: str = "document-understand-ocr-ai-agent"
    port: int
    log_level: str
    debug: bool

    # Vertex AI / Gemini
    google_application_credentials: str
    vertex_ai_project_id: str
    vertex_ai_location: str
    gemini_model: str
    gcp_private_key_id: str
    gcp_private_key: str
    gcp_client_email: str
    gcp_client_id: str

    # OCR settings
    ocr_image_min_width: int
    ocr_image_min_height: int
    ocr_page_vision_threshold: int
    ocr_pdf_dpi: int

    # Auth
    auth_enabled: bool
    jwt_secret_key: str = Field(
        alias="jwt_secret", validation_alias="JWT_SECRET"
    )
    jwt_algorithm: str

    # Langfuse observability
    langfuse_enabled: bool
    langfuse_public_key: str
    langfuse_secret_key: str
    langfuse_host: str


settings = LocalSettings()
