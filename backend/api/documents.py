# documents.py — document upload, list, detail, delete, and file-stream endpoints

import logging
import uuid
from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Request, UploadFile, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from core.limiter import limiter
from core.security import require_role
from db.session import get_db
from models.orm import User, UserRole
from repositories.document_repo import DocumentRepository
from services.document_storage import (
    StorageError,
    generate_presigned_download_url,
    sanitize_download_filename,
    stream_document,
)
from services.ingestion_service import (
    delete_file,
    run_ingestion,
    save_file,
    settings,
    validate_upload,
)

_log = logging.getLogger(__name__)

router = APIRouter(prefix="/documents", tags=["documents"])

MAX_UPLOAD_BYTES = settings.max_file_size_mb * 1024 * 1024


class DocumentOut(BaseModel):
    id: uuid.UUID
    original_filename: str
    size_bytes: int
    page_count: int | None
    status: str
    error_message: str | None
    chunk_count: int = 0
    created_at: datetime

    model_config = {"from_attributes": True}


class UploadResponse(BaseModel):
    document_id: uuid.UUID
    status: str


class DocumentAccessUrlResponse(BaseModel):
    url: str
    expires_in_seconds: int


@router.post("", response_model=UploadResponse, status_code=202)
@limiter.limit("5/minute")
async def upload_document(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(UserRole.LAWYER)),
):
    """
    Upload a PDF. Returns 202 immediately; ingestion runs in the background.
    Only Lawyers can upload — Associates and Paralegals cannot.
    firm_id comes from the JWT.
    """
    content = b""
    chunk_size = 64 * 1024
    while True:
        piece = await file.read(chunk_size)
        if not piece:
            break
        content += piece
        if len(content) > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413,
                detail=f"File exceeds the {settings.max_file_size_mb} MB limit",
            )

    repo = DocumentRepository(db)
    firm_doc_count = repo.count_documents_in_firm(current_user.firm_id)

    error = validate_upload(file.filename or "", content, firm_doc_count)
    if error:
        raise HTTPException(status_code=400, detail=error)

    # Persist under a firm-scoped server-generated UUID key — never trust client filename.
    try:
        stored_name = save_file(content, firm_id=current_user.firm_id)
    except StorageError:
        _log.exception("Storage write failed during document upload for firm_id=%s", current_user.firm_id)
        raise HTTPException(status_code=503, detail="Document storage is temporarily unavailable")

    try:
        doc = repo.create_document(
            firm_id=current_user.firm_id,
            uploaded_by=current_user.id,
            original_filename=sanitize_download_filename(file.filename or "unknown.pdf"),
            stored_filename=stored_name,
            size_bytes=len(content),
        )
        db.commit()
        db.refresh(doc)
    except Exception:
        db.rollback()
        # Clean up stored object so failed DB commits do not leave orphaned files.
        try:
            delete_file(stored_name, expected_firm_id=current_user.firm_id)
        except Exception:
            _log.warning("Failed to clean up orphaned object after DB rollback")
        raise HTTPException(status_code=500, detail="Failed to save document metadata")

    background_tasks.add_task(run_ingestion, str(doc.id))
    return UploadResponse(document_id=doc.id, status=doc.status.value)


@router.get("", response_model=list[DocumentOut])
def list_documents(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(
        UserRole.LAWYER, UserRole.ASSOCIATE, UserRole.PARALEGAL,
    )),
):
    """List all documents for this firm. Readable by all firm members."""
    repo = DocumentRepository(db)
    docs = repo.list_documents(current_user.firm_id)
    result = []
    for doc in docs:
        chunk_count = repo.count_chunks(current_user.firm_id, doc.id)
        out = DocumentOut.model_validate(doc)
        out.chunk_count = chunk_count
        result.append(out)
    return result


@router.get("/{document_id}", response_model=DocumentOut)
def get_document(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(
        UserRole.LAWYER, UserRole.ASSOCIATE, UserRole.PARALEGAL,
    )),
):
    """Get a single document's status and details. Returns 404 for another firm's document."""
    repo = DocumentRepository(db)
    doc = repo.get_document(current_user.firm_id, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    chunk_count = repo.count_chunks(current_user.firm_id, doc.id)
    out = DocumentOut.model_validate(doc)
    out.chunk_count = chunk_count
    return out


@router.delete("/{document_id}", status_code=204)
def delete_document(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(UserRole.LAWYER)),
):
    """
    Delete a document, its chunks, and the stored PDF object.
    Only the Lawyer can delete. Returns 404 for another firm's document.
    """
    repo = DocumentRepository(db)
    doc = repo.get_document(current_user.firm_id, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    stored_name = doc.stored_filename
    repo.delete_document(doc)
    db.commit()

    # Remove stored file after DB commit — never delete a file whose row failed to delete.
    try:
        delete_file(stored_name, expected_firm_id=current_user.firm_id)
    except (StorageError, ValueError, PermissionError):
        _log.warning("Post-delete storage cleanup failed for document_id=%s", document_id)


@router.get("/{document_id}/file")
def stream_document_file(
    document_id: uuid.UUID,
    download: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(
        UserRole.LAWYER, UserRole.ASSOCIATE, UserRole.PARALEGAL,
    )),
):
    """
    Stream the raw PDF file using Bearer header authentication (no JWT in query strings).
    Tenant-scoped: only returns documents belonging to the caller's firm.
    """
    repo = DocumentRepository(db)
    doc = repo.get_document(current_user.firm_id, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    try:
        stream = stream_document(doc.stored_filename, expected_firm_id=current_user.firm_id)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="File not found on storage")
    except (ValueError, PermissionError):
        raise HTTPException(status_code=404, detail="Document not found")
    except StorageError:
        _log.exception("Storage read failed for document_id=%s", document_id)
        raise HTTPException(status_code=503, detail="Document storage is temporarily unavailable")

    safe_name = sanitize_download_filename(doc.original_filename)
    disposition = "attachment" if download else "inline"
    return StreamingResponse(
        stream,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'{disposition}; filename="{safe_name}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/{document_id}/access-url", response_model=DocumentAccessUrlResponse)
def get_document_access_url(
    document_id: uuid.UUID,
    download: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(
        UserRole.LAWYER, UserRole.ASSOCIATE, UserRole.PARALEGAL,
    )),
):
    """
    Return a short-lived private S3 presigned URL after verifying authentication and firm ownership.
    Only enabled when DOCUMENT_STORAGE_BACKEND=s3.
    """
    if settings.document_storage_backend != "s3":
        raise HTTPException(status_code=400, detail="Presigned URLs require S3 storage backend")

    repo = DocumentRepository(db)
    doc = repo.get_document(current_user.firm_id, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    try:
        ttl = max(15, min(int(settings.document_presigned_url_ttl_seconds), 300))
        url = generate_presigned_download_url(
            doc.stored_filename,
            original_filename=doc.original_filename,
            download=download,
            expected_firm_id=current_user.firm_id,
            expires_seconds=ttl,
        )
    except (ValueError, PermissionError):
        raise HTTPException(status_code=404, detail="Document not found")
    except StorageError:
        _log.exception("Failed to issue presigned URL for document_id=%s", document_id)
        raise HTTPException(status_code=503, detail="Document storage is temporarily unavailable")

    return DocumentAccessUrlResponse(url=url, expires_in_seconds=ttl)
