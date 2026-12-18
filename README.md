# DocuForge — Self-Hosted Document & PDF Converter

A lightweight, self-hosted document and PDF converter powered by **FastAPI**, **PyMuPDF**, **pdf2docx**, and **LibreOffice**, paired with an interactive circular radial drop-wheel web UI.

## Features

- **Interactive Radial Drop Wheel UI** (`static/index.html`):
  - Drag and drop files directly onto any wedge (or click a wedge to browse)
  - Live progress ring in the center hub
  - **6 Built-in Actions**:
    - **To PDF**: Convert `.docx`, `.doc`, `.xlsx`, `.xls`, `.pptx`, `.txt`, `.png`, `.jpg`, `.jpeg` to `.pdf`
    - **To Word**: Convert `.pdf` to `.docx`
    - **To Excel**: Convert `.pdf` to `.xlsx`
    - **To Image**: Render `.pdf` pages to `.png` (single page or `.zip` archive for multi-page PDFs)
    - **Compress PDF**: Reduce `.pdf` file size
    - **Merge PDFs**: Combine multiple `.pdf` files into a single `merged.pdf`
  - **Batch Downloads**: Download individual converted files or bundle all completed items into a `.zip`
  - **Offline Demo Mode**: Automatically activates when opened via `file://` or when the backend is unreachable (can also be toggled via the status pill)
- **Additional API Capabilities**:
  - **Split PDF** (`POST /api/pdf/split`) with flexible page range selection (e.g. `1-3,5`)
- **Automatic Cleanup**: Temporary job directories in `tmp/` expire and are removed automatically after 15 minutes.

## Project Structure

```text
.
├── main.py               # FastAPI backend & conversion endpoints
├── static/
│   └── index.html        # Single-page radial wheel web UI
├── requirements.txt      # Python dependencies
├── Dockerfile            # Python 3.11-slim + LibreOffice + CJK fonts
├── docker-compose.yml    # Container setup exposing port 8090
└── .gitignore
```

## Quick Start

### Option 1: Docker Compose (Recommended)

Docker includes Python, all pip dependencies, LibreOffice (`writer`, `calc`, `impress`), and `fonts-noto-cjk` out of the box.

```bash
docker compose up -d --build
```

Then open [http://localhost:8090](http://localhost:8090) in your browser.

To stop the container:

```bash
docker compose down
```

### Option 2: Run Locally with Python

**Prerequisites:**
- Python 3.11+
- LibreOffice (`soffice` available in `PATH` for Office-to-PDF and LibreOffice-backed conversions)

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8090
```

Then open [http://localhost:8090](http://localhost:8090).

## API Reference

| Method | Endpoint | Parameters | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/health` | — | Health check (`{"status": "ok"}`) |
| `POST` | `/api/convert` | `file` (file), `target_format` (form) | Convert a file to `pdf`, `docx`, `xlsx`, `png`, `jpg`, `jpeg`, etc. |
| `POST` | `/api/pdf/merge` | `files` (multiple files) | Merge multiple PDFs into `merged.pdf` |
| `POST` | `/api/pdf/split` | `file` (file), `pages` (form, optional) | Split PDF by page ranges (e.g. `1-3,5`; empty = all pages) into a `.zip` |
| `POST` | `/api/pdf/compress` | `file` (file), `quality` (form: `low`, `medium`, `high`) | Compress a PDF (`medium` by default) |
| `GET` | `/api/download/{job_id}/{filename}` | — | Download a converted output file |

Conversion endpoints return JSON with `download_url` and `filename`:

```json
{
  "download_url": "/api/download/<job_id>/<filename>",
  "filename": "<filename>"
}
```
