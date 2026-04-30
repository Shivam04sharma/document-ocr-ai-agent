<div align="center">

# 📄 Document_understand OCR AI Agent

**A production-grade, multi-format document extraction engine powered by Google Vertex AI (Gemini)**

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?style=flat&logo=fastapi&logoColor=white)
![Vertex AI](https://img.shields.io/badge/Vertex_AI-Gemini_2.0_Flash-4285F4?style=flat&logo=google-cloud&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Ready-2496ED?style=flat&logo=docker&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green?style=flat)
![DPDP](https://img.shields.io/badge/DPDP_2023-Compliant-orange?style=flat)

*Accepts PDFs (digital + scanned), images, DOCX, and plain text — extracts structured text, tables, and embedded visuals — returns clean per-page output via a single API call.*

</div>

---

## Table of Contents

- [Overview](#overview)
- [Supported File Formats](#supported-file-formats)
- [Architecture & Processing Pipeline](#architecture--processing-pipeline)
- [Project Structure](#project-structure)
- [API Reference](#api-reference)
- [Configuration](#configuration)
- [Running Locally](#running-locally)
- [Docker Deployment](#docker-deployment)
- [Security & DPDP Compliance](#security--dpdp-compliance)

---

## Overview

**Document_understand OCR AI Agent** is a FastAPI-based microservice that extracts meaningful, structured data from any document — regardless of whether it is a clean digital PDF, a scanned image-heavy PDF, a photo of a document, a Word file, or plain text.

It uses a **three-path parallel extraction strategy** for PDFs and a **single vision call** for images, returning clean per-page text and tables in a single API call.


---

## Supported File Formats

| Format | MIME Type | Processing Method |
|--------|-----------|-------------------|
| PDF | `application/pdf` | 3-path parallel: digital text + scanned OCR + vision (image-heavy pages → full Vision AI) |
| PNG | `image/png` | Full OCR via Gemini Vision |
| JPEG / JPG | `image/jpeg` | Full OCR via Gemini Vision |
| TIFF / TIF | `image/tiff` | Full OCR via Gemini Vision |
| BMP | `image/bmp` | Full OCR via Gemini Vision |
| WEBP | `image/webp` | Full OCR via Gemini Vision |
| DOCX | `application/vnd.openxmlformats-officedocument.wordprocessingml.document` | Paragraph text extraction via python-docx |
| TXT | `text/plain` | Raw text passthrough |

---

## Architecture & Processing Pipeline

```
Incoming File
      │
      ▼
 detect_file_type()
      │
      ├─── PDF ──────────────────────────────────────────────────────────┐
      │                                                                   │
      │   ┌─────────────────────────────────────────────────────────┐    │
      │   │           3 Paths run in PARALLEL (asyncio.gather)      │    │
      │   │                                                         │    │
      │   │  Path 1 — Digital    Path 2 — Scanned    Path 3 — Vision    │
      │   │  pdfplumber          PyMuPDF              PyMuPDF +     │    │
      │   │  text + tables       get_text()           Gemini        │    │
      │   └─────────────────────────────────────────────────────────┘    │
      │                          │                                        │
      │              Image-heavy pages detected?                          │
      │                YES → Full page rendered → Vertex AI Vision        │
      │                NO  → Merge text + image descriptions              │
      │                          │                                        │
      │                    merge_pages()                                  │
      │                          │                                        │
      ├─── IMAGE ────────────────┤                                        │
      │    Gemini Vision OCR     │                                        │
      │                          │                                        │
      ├─── DOCX ─────────────────┤                                        │
      │    python-docx           │                                        │
      │                          │                                        │
      └─── TXT ──────────────────┘                                        │
                                 │
                                 ▼
                        ExtractionResponse
                    {job_id, files[], total_time_seconds}
```

### PDF Processing — Three Paths Explained

**Path 1 — Digital Text Extraction (`pdfplumber`)**
Extracts selectable text and structured tables from each page. Flags pages as `image_heavy` when extracted text length falls below the configured threshold — those pages are routed to Vision AI.

**Path 2 — Scanned Text Extraction (`PyMuPDF`)**
Uses PyMuPDF's `get_text()` on every page. For truly scanned pages this returns empty — the vision fallback covers those. For partially digital pages it provides a secondary text source.

**Path 3 — Embedded Image Vision (`PyMuPDF + Gemini`)**
Extracts all embedded images from the PDF (filtered by minimum width/height to skip icons and decorative elements). Each image is sent to Gemini Vision. Results are merged back into the page text at the correct vertical position.

**Heavy Page Handling**
When a page is flagged as image-heavy, the entire page is rendered to PNG at the configured DPI and sent to Gemini Vision for full-page OCR. Embedded image processing is skipped for those pages to avoid duplication.

**Merge Strategy**
`merge_pages()` combines all three paths per page — text blocks and image descriptions are sorted by vertical position (`y`) to preserve reading order, producing a single coherent text string per page.

---

## Project Structure

```
OCR_AI_Agent/
├── src/
│   ├── main.py                  # FastAPI app, middleware, health endpoints
│   ├── deps.py                  # JWT auth dependency
│   ├── config/
│   │   ├── __init__.py          # Config loader
│   │   └── config_local.py      # Local environment settings
│   ├── extractors/
│   │   ├── digital.py           # Path 1 — pdfplumber text + table extraction
│   │   ├── scanned.py           # Path 2 — PyMuPDF scanned text extraction
│   │   └── vision.py            # Path 3 — Gemini Vision image/page extraction
│   ├── merger/
│   │   └── merge.py             # Merges all three extraction paths per page
│   ├── routes/
│   │   └── extract.py           # POST /api/v1/extract endpoint
│   ├── schemas/
│   │   └── response.py          # Pydantic response models
│   └── utils/
│       └── file_handler.py      # File type detection, temp save, cleanup
└── requirements.txt             # Python dependencies
```

---

## API Reference

### Base Path

All endpoints are served under `/document-understand`.

---

### `POST /api/v1/extract`

Extract text and tables from one or more documents.

**Request**

| Field | Type | Description |
|-------|------|-------------|
| `files` | `multipart/form-data` | One or more files (PDF, DOCX, TXT, PNG, JPEG, TIFF, BMP, WEBP) |

**Example**

```bash
curl -X POST "{BASE_URL}/document-understand/api/v1/extract" \
  -H "Authorization: Bearer <your_token>" \
  -F "files=@invoice.pdf" \
  -F "files=@scan.jpg"
```

**Success Response**

```json
{
  "job_id": "3f7a1c2e-...",
  "total_time_seconds": 2.341,
  "files": [
    {
      "filename": "invoice.pdf",
      "status": "success",
      "error": null,
      "pages": [
        {
          "page_num": 1,
          "text": "TAX INVOICE\nINV-2024-00123 ...",
          "tables": [
            {
              "headers": ["Item", "Qty", "Rate", "Amount"],
              "rows": [
                {"Item": "Laptop", "Qty": "2", "Rate": "22600", "Amount": "45200"}
              ]
            }
          ]
        }
      ]
    }
  ]
}
```

**Error Response**

```json
{
  "filename": "corrupt.pdf",
  "status": "failed",
  "error": "Unsupported file type"
}
```

---

### `GET /health`

Returns service health status.

```json
{
  "status": "ok",
  "service": "document-understand-ocr-ai-agent",
  "version": "1.0.0",
  "env": "local",
  "app_instance": "hostname"
}
```

> Also available at `/actuator/health` for infrastructure health checks.

---

### Swagger UI

Available at `/document-understand/docs` when `DEBUG=true`. Disabled in production.

---

## Configuration

All configuration is injected via environment variables. Fill in `.env` with your values.

> ⚠️ **Never commit secrets to version control.** Add `.env` to your `.gitignore`.

| Variable | Description |
|----------|-------------|
| `ENV` | Environment name (`local`) |
| `SERVICE_NAME` | Service identifier |
| `LOG_LEVEL` | Logging verbosity (`debug`, `info`, `warning`, `error`) |
| `DEBUG` | Enables Swagger UI and hot reload (`true` / `false`) |
| `GOOGLE_APPLICATION_CREDENTIALS` | Path to GCP service account JSON (optional if using key fields below) |
| `VERTEX_AI_PROJECT_ID` | GCP project ID |
| `VERTEX_AI_LOCATION` | Vertex AI region|
| `GEMINI_MODEL` | Gemini model name  |
| `GCP_PRIVATE_KEY_ID` | Service account private key ID |
| `GCP_PRIVATE_KEY` | Service account private key (PEM format) |
| `GCP_CLIENT_EMAIL` | Service account email |
| `GCP_CLIENT_ID` | Service account client ID |
| `OCR_IMAGE_MIN_WIDTH` | Minimum image width (px) to process via Vision AI |
| `OCR_IMAGE_MIN_HEIGHT` | Minimum image height (px) to process via Vision AI |
| `OCR_PAGE_VISION_THRESHOLD` | Character count below which a page is treated as image-heavy |
| `OCR_PDF_DPI` | DPI for rendering scanned/heavy pages to PNG |
| `AUTH_ENABLED` | `true` / `false` — enables JWT Bearer auth |
| `JWT_SECRET` | Secret key for JWT verification |
| `JWT_ALGORITHM` | JWT algorithm  |
| `LANGFUSE_ENABLED` | `true` / `false` — enables LLM tracing |
| `LANGFUSE_PUBLIC_KEY` | Langfuse public key |
| `LANGFUSE_SECRET_KEY` | Langfuse secret key |
| `LANGFUSE_HOST` | Langfuse server URL |

---

## Running Locally

**Prerequisites**

- Python 3.11+
- `pip` or `uv` (`pip install uv`)
- Valid GCP service account with Vertex AI access

**Steps**

```bash
# 1. Clone the repository
git clone https://github.com/<your-username>/OCR_AI_Agent.git
cd OCR_AI_Agent

# 2. Install dependencies
pip install -r requirements.txt

# 3. Fill in your GCP credentials
# Edit .env with your values

# 4. Run the service
cd src
python main.py
```

The service starts at `http://localhost:{PORT}` — PORT is defined in `.env.local`.

---

## Docker Deployment

```bash
# Build the image
docker build -t document-understand-ocr-ai-agent .

# Run with environment file
docker run --env-file .env document-understand-ocr-ai-agent
```

**What the Dockerfile does:**
- Base image: `python:3.11-slim`
- Runs as non-root user `appuser` for security
- Installs only required system packages
- Sets `PYTHONUNBUFFERED=1` for proper log streaming

---

## Security & DPDP Compliance

This service is designed with **India's Digital Personal Data Protection (DPDP) Act, 2023** principles in mind.

### 🔐 Authentication & Authorization

- JWT Bearer Token auth via `AUTH_ENABLED=true`
- Unauthenticated requests receive `401 Unauthorized`
- Stateless — no session data stored server-side
- Token verification via `python-jose` with configurable algorithm

### 🗑️ Data Minimization

- Uploaded files are saved to a **temp file**, processed, and **immediately deleted** via `cleanup()` — never persisted
- Only extracted text and tables are returned — raw bytes never stored or logged

### 🔇 No Sensitive Data in Logs

- `structlog` logs only operational metadata (filename, elapsed time, page counts)
- File contents and extracted text are **never written to logs**
- Errors log only the exception message — not document content

### 🔑 Secrets Management

- All credentials injected via **environment variables** — never hardcoded
- `.env` is for local dev only — must be in `.gitignore`
- Production deployments should use a secrets manager (GCP Secret Manager, Vault, etc.)

### 🐳 Non-Root Container

- Container runs as dedicated non-root `appuser` — limits blast radius of any container escape

### 🌐 Transport Security

- Designed to run **behind a reverse proxy or API gateway** (Kong, Nginx, GCP Load Balancer) that enforces HTTPS/TLS
- No ports exposed in documentation — managed via environment variables and infrastructure config only

### DPDP Alignment Summary

| DPDP Requirement | How This Service Addresses It |
|------------------|-------------------------------|
| Purpose Limitation | Extracts and returns data only — no secondary use or storage |
| Data Minimization | Files deleted immediately post-processing; only structured output retained |
| Storage Limitation | No database, no file storage — purely stateless processing |
| Security Safeguards | JWT auth, non-root container, secrets via env vars, no content logging |
| Accountability | Structured logs with `job_id` for every request — full audit trail without PII |


---

<div align="center">

> This service processes documents transiently — no document content is stored, persisted, or shared beyond the scope of a single API request.

</div>
