"""Document_understand OCR AI Agent Service."""

import socket
from contextlib import asynccontextmanager

import structlog
import uvicorn
from config import settings
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse
from routes.extract import router as extract_router

logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        from langfuse_config import init_langfuse

        init_langfuse()
    except ImportError:
        logger.warning("langfuse_not_available")

    logger.info("startup", service=settings.service_name, env=settings.env, port=settings.port)
    yield
    logger.info("shutdown", service=settings.service_name)


app = FastAPI(
    title="Document_understand OCR AI Agent",
    version="1.0.0",
    description="Multi-format document extraction engine powered by Vertex AI (gemini-2.0-flash).",
    lifespan=lifespan,
    root_path="/document-understand",
    docs_url="/docs" if settings.debug else None,
    redoc_url="/redoc" if settings.debug else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.error("unhandled_exception", path=request.url.path, error=str(exc))
    return JSONResponse(
        status_code=500,
        content={"error": "INTERNAL_ERROR", "message": "An unexpected error occurred."},
    )


app.include_router(extract_router, prefix="/api/v1", tags=["extraction"])


@app.get("/health", tags=["health"])
@app.get("/actuator/health", tags=["health"])
async def health():
    return {
        "status": "ok",
        "service": settings.service_name,
        "version": app.version,
        "env": settings.env,
        "app_instance": socket.gethostname(),
    }


def custom_openapi():
    if app.openapi_schema:
        return app.openapi_schema
    schema = get_openapi(
        title=app.title,
        version=app.version,
        description=app.description,
        routes=app.routes,
    )
    # Fix multipart file upload — Swagger shows array<string> by default
    for path in schema.get("paths", {}).values():
        for operation in path.values():
            req_body = operation.get("requestBody", {})
            content = req_body.get("content", {})
            form = content.get("multipart/form-data", {})
            form_schema = form.get("schema", {})
            props = form_schema.get("properties", {})
            if "files" in props:
                props["files"] = {
                    "type": "array",
                    "items": {"type": "string", "format": "binary"},
                }
    schema["components"]["securitySchemes"] = {
        "BearerAuth": {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT",
        }
    }
    schema["security"] = [{"BearerAuth": []}]
    app.openapi_schema = schema
    return schema


app.openapi = custom_openapi


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=settings.port, reload=settings.debug)
