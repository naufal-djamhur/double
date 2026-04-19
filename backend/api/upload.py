"""File upload endpoint for document processing."""
import os
import uuid

import structlog
from fastapi import APIRouter, HTTPException, UploadFile, File

log = structlog.get_logger()
router = APIRouter(prefix="/upload", tags=["upload"])

UPLOAD_DIR = "./data/uploads"
ALLOWED_EXTENSIONS = {".pdf", ".txt", ".md", ".docx", ".doc", ".csv", ".json"}
MAX_SIZE_MB = 20


@router.post("/")
async def upload_file(file: UploadFile = File(...)):
    os.makedirs(UPLOAD_DIR, exist_ok=True)

    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"File type '{ext}' not supported. Allowed: {', '.join(ALLOWED_EXTENSIONS)}"
        )

    content = await file.read()
    size_mb = len(content) / (1024 * 1024)
    if size_mb > MAX_SIZE_MB:
        raise HTTPException(
            status_code=413,
            detail=f"File too large ({size_mb:.1f} MB). Max: {MAX_SIZE_MB} MB"
        )

    file_id = str(uuid.uuid4())
    save_path = os.path.join(UPLOAD_DIR, f"{file_id}{ext}")

    with open(save_path, "wb") as f:
        f.write(content)

    log.info("file_uploaded", file_id=file_id, filename=file.filename, size_mb=round(size_mb, 2))

    return {
        "file_id": file_id,
        "filename": file.filename,
        "path": save_path,
        "size_bytes": len(content),
        "extension": ext,
    }
