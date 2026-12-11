import asyncio
import os
import shutil
import subprocess
import time
import uuid
import zipfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import List

import fitz  # PyMuPDF
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pdf2docx import Converter

BASE_DIR = Path(__file__).resolve().parent
TEMP_DIR = BASE_DIR / "tmp"
STATIC_DIR = BASE_DIR / "static"
TEMP_DIR.mkdir(parents=True, exist_ok=True)
FILE_TTL_SECONDS = 15 * 60


async def cleanup_expired_files() -> None:
    """Periodically remove temporary job directories older than 15 minutes."""
    while True:
        now = time.time()
        for entry in TEMP_DIR.iterdir():
            try:
                if entry.is_dir() and (now - entry.stat().st_mtime) > FILE_TTL_SECONDS:
                    shutil.rmtree(entry, ignore_errors=True)
            except OSError:
                pass
        await asyncio.sleep(60)


@asynccontextmanager
async def lifespan(_: FastAPI):
    task = asyncio.create_task(cleanup_expired_files())
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(title="DocuForge Document Converter", lifespan=lifespan)


def create_job_dir() -> tuple[str, Path]:
    job_id = uuid.uuid4().hex
    job_dir = TEMP_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    return job_id, job_dir


def run_soffice(input_path: Path, target_format: str, out_dir: Path) -> Path:
    cmd = [
        "soffice",
        "--headless",
        "--convert-to",
        target_format,
        "--outdir",
        str(out_dir),
        str(input_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if proc.returncode != 0:
        raise HTTPException(status_code=500, detail=f"LibreOffice error: {proc.stderr or proc.stdout}")
    expected = out_dir / f"{input_path.stem}.{target_format}"
    if not expected.exists():
        matches = list(out_dir.glob(f"*.{target_format}"))
        if not matches:
            raise HTTPException(status_code=500, detail="Converted output file not found")
        return matches[0]
    return expected


def parse_page_ranges(spec: str, total_pages: int) -> List[int]:
    if not spec.strip():
        return list(range(total_pages))
    pages: List[int] = []
    for part in spec.split(","):
        part = part.strip()
        if "-" in part:
            start_s, end_s = part.split("-", 1)
            start, end = max(1, int(start_s)), min(total_pages, int(end_s))
            pages.extend(range(start - 1, end))
        else:
            idx = int(part) - 1
            if 0 <= idx < total_pages:
                pages.append(idx)
    return sorted(set(pages))


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.post("/api/convert")
async def convert_file(file: UploadFile = File(...), target_format: str = Form(...)):
    target = target_format.lower().lstrip(".")
    job_id, job_dir = create_job_dir()
    src_path = job_dir / (file.filename or "upload")
    src_path.write_bytes(await file.read())
    src_ext = src_path.suffix.lower().lstrip(".")

    if src_ext == "pdf" and target == "docx":
        out_path = job_dir / f"{src_path.stem}.docx"
        cv = Converter(str(src_path))
        cv.convert(str(out_path))
        cv.close()
    elif src_ext == "pdf" and target in {"png", "jpg", "jpeg"}:
        doc = fitz.open(src_path)
        if len(doc) == 1:
            out_path = job_dir / f"{src_path.stem}.{target}"
            doc[0].get_pixmap(dpi=150).save(str(out_path))
        else:
            out_path = job_dir / f"{src_path.stem}_pages.zip"
            with zipfile.ZipFile(out_path, "w") as zf:
                for i, page in enumerate(doc, start=1):
                    img_path = job_dir / f"page_{i}.{target}"
                    page.get_pixmap(dpi=150).save(str(img_path))
                    zf.write(img_path, img_path.name)
        doc.close()
    else:
        out_path = run_soffice(src_path, target, job_dir)

    return {"download_url": f"/api/download/{job_id}/{out_path.name}", "filename": out_path.name}


@app.post("/api/pdf/merge")
async def merge_pdfs(files: List[UploadFile] = File(...)):
    job_id, job_dir = create_job_dir()
    merged = fitz.open()
    for f in files:
        p = job_dir / (f.filename or f"{uuid.uuid4().hex}.pdf")
        p.write_bytes(await f.read())
        with fitz.open(p) as doc:
            merged.insert_pdf(doc)
    out_path = job_dir / "merged.pdf"
    merged.save(str(out_path))
    merged.close()
    return {"download_url": f"/api/download/{job_id}/{out_path.name}", "filename": out_path.name}


@app.post("/api/pdf/split")
async def split_pdf(file: UploadFile = File(...), pages: str = Form("")):
    job_id, job_dir = create_job_dir()
    src_path = job_dir / (file.filename or "input.pdf")
    src_path.write_bytes(await file.read())
    doc = fitz.open(src_path)
    indices = parse_page_ranges(pages, len(doc))
    out_path = job_dir / f"{src_path.stem}_split.zip"
    with zipfile.ZipFile(out_path, "w") as zf:
        for idx in indices:
            single = fitz.open()
            single.insert_pdf(doc, from_page=idx, to_page=idx)
            part_path = job_dir / f"page_{idx + 1}.pdf"
            single.save(str(part_path))
            single.close()
            zf.write(part_path, part_path.name)
    doc.close()
    return {"download_url": f"/api/download/{job_id}/{out_path.name}", "filename": out_path.name}


@app.post("/api/pdf/compress")
async def compress_pdf(file: UploadFile = File(...), quality: str = Form("medium")):
    job_id, job_dir = create_job_dir()
    src_path = job_dir / (file.filename or "input.pdf")
    src_path.write_bytes(await file.read())
    out_path = job_dir / f"{src_path.stem}_compressed.pdf"
    doc = fitz.open(src_path)
    deflate_level = 4 if quality == "high" else 3 if quality == "medium" else 1
    doc.save(str(out_path), garbage=deflate_level, deflate=True, clean=True)
    doc.close()
    return {"download_url": f"/api/download/{job_id}/{out_path.name}", "filename": out_path.name}


@app.get("/api/download/{job_id}/{filename}")
def download_file(job_id: str, filename: str):
    file_path = (TEMP_DIR / job_id / filename).resolve()
    if not str(file_path).startswith(str(TEMP_DIR.resolve())) or not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found or expired")
    return FileResponse(path=file_path, filename=filename)


app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")
