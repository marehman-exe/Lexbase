# documents.py — document upload, list, detail, delete, and file-stream endpoints

import logging
import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Request, UploadFile, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from core.limiter import limiter
from core.security import require_role
from db.session import get_db
from models.orm import User, UserRole
from repositories.document_repo import DocumentRepository
from services.document_storage import (
    StorageError,
    read_document,
    sanitize_download_filename,
    stream_document,
)
from services.ingestion_service import (
    compute_content_fingerprint,
    delete_file,
    run_ingestion,
    save_file,
    settings,
    validate_upload,
)

_log = logging.getLogger(__name__)

router = APIRouter(prefix="/documents", tags=["documents"])

MAX_UPLOAD_BYTES = settings.max_file_size_mb * 1024 * 1024
MAX_UPLOAD_FILES = 1000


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


class BulkUploadItem(BaseModel):
    filename: str
    status: Literal["accepted", "duplicate", "rejected"]
    document_id: uuid.UUID | None = None
    detail: str | None = None


class BulkUploadResponse(BaseModel):
    results: list[BulkUploadItem]
    uploaded: int
    duplicates: int
    rejected: int


def _known_content_fingerprints(
    repo: DocumentRepository,
    firm_id: uuid.UUID | None,
) -> dict[str, str]:
    """Backfill legacy documents once, then return fingerprints mapped to filenames."""
    fingerprints: dict[str, str] = {}

    for doc in repo.list_documents(firm_id):
        fingerprint = doc.content_fingerprint
        if fingerprint is None:
            try:
                content = read_document(doc.stored_filename, expected_firm_id=firm_id)
            except (FileNotFoundError, PermissionError, StorageError, ValueError):
                _log.warning(
                    "Could not fingerprint existing document_id=%s for duplicate detection",
                    doc.id,
                )
                continue
            fingerprint = compute_content_fingerprint(content)
            if fingerprint is None or fingerprint in fingerprints:
                continue
            doc.content_fingerprint = fingerprint

        if fingerprint:
            fingerprints.setdefault(fingerprint, doc.original_filename)

    return fingerprints


def _cleanup_uploaded_file(
    stored_name: str,
    firm_id: uuid.UUID | None,
    document_id: uuid.UUID | None = None,
) -> None:
    try:
        delete_file(stored_name, expected_firm_id=firm_id)
    except (StorageError, ValueError, PermissionError):
        _log.warning("Failed to clean up orphaned upload for document_id=%s", document_id)


async def _read_upload_with_limit(file: UploadFile) -> tuple[bytes | None, str | None]:
    content = bytearray()
    while True:
        piece = await file.read(64 * 1024)
        if not piece:
            break
        content.extend(piece)
        if len(content) > MAX_UPLOAD_BYTES:
            await file.close()
            return None, f"File exceeds the {settings.max_file_size_mb} MB limit"
    return bytes(content), None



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
    content, read_error = await _read_upload_with_limit(file)
    if read_error:
        raise HTTPException(status_code=413, detail=read_error)
    if content is None:
        raise RuntimeError("Upload reader returned no content without an error")

    repo = DocumentRepository(db)
    repo.lock_firm_documents(current_user.firm_id)
    firm_doc_count = repo.count_documents_in_firm(current_user.firm_id)

    error = validate_upload(file.filename or "", content, firm_doc_count)
    if error:
        raise HTTPException(status_code=400, detail=error)

    content_fingerprint = compute_content_fingerprint(content)
    fingerprints = (
        _known_content_fingerprints(repo, current_user.firm_id)
        if content_fingerprint
        else {}
    )
    if content_fingerprint and content_fingerprint in fingerprints:
        db.commit()
        raise HTTPException(
            status_code=409,
            detail=(
                "Duplicate document content matches existing file "
                f"'{fingerprints[content_fingerprint]}'"
            ),
        )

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
            content_fingerprint=content_fingerprint,
        )
        document_id = doc.id
        document_status = doc.status.value
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        _cleanup_uploaded_file(stored_name, current_user.firm_id)
        if content_fingerprint and repo.get_document_by_content_fingerprint(
            current_user.firm_id,
            content_fingerprint,
        ):
            raise HTTPException(
                status_code=409,
                detail="A document with the same extracted content already exists",
            ) from exc
        _log.exception("Database integrity error while saving document metadata")
        raise HTTPException(status_code=500, detail="Failed to save document metadata") from exc
    except SQLAlchemyError as exc:
        db.rollback()
        _cleanup_uploaded_file(stored_name, current_user.firm_id)
        _log.exception("Database error while saving document metadata")
        raise HTTPException(status_code=500, detail="Failed to save document metadata") from exc

    background_tasks.add_task(run_ingestion, str(document_id))
    return UploadResponse(document_id=document_id, status=document_status)


@router.post("/bulk", response_model=BulkUploadResponse, status_code=202)
@limiter.limit("5/minute")
async def upload_documents(
    request: Request,
    background_tasks: BackgroundTasks,
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(UserRole.LAWYER)),
):
    """Accept up to 1,000 PDFs, reporting per-file validation and duplicate outcomes."""
    if not files:
        raise HTTPException(status_code=400, detail="Select at least one PDF")
    if len(files) > MAX_UPLOAD_FILES:
        raise HTTPException(
            status_code=413,
            detail=f"A maximum of {MAX_UPLOAD_FILES} documents can be uploaded at once",
        )

    repo = DocumentRepository(db)
    repo.lock_firm_documents(current_user.firm_id)
    firm_doc_count = repo.count_documents_in_firm(current_user.firm_id)
    fingerprints = (
        _known_content_fingerprints(repo, current_user.firm_id)
        if firm_doc_count < settings.max_docs_per_firm
        else {}
    )
    results_by_index: list[BulkUploadItem | None] = [None] * len(files)
    staged_uploads: list[tuple[int, str, str, int, str | None]] = []

    for index, file in enumerate(files):
        filename = file.filename or "unknown.pdf"
        if firm_doc_count >= settings.max_docs_per_firm:
            results_by_index[index] = BulkUploadItem(
                filename=filename,
                status="rejected",
                detail=f"Document limit ({settings.max_docs_per_firm}) reached for this firm",
            )
            continue

        content, read_error = await _read_upload_with_limit(file)
        if read_error:
            results_by_index[index] = BulkUploadItem(
                filename=filename,
                status="rejected",
                detail=read_error,
            )
            continue

        if content is None:
            raise RuntimeError("Upload reader returned no content without an error")
        validation_error = validate_upload(filename, content, firm_doc_count)
        if validation_error:
            results_by_index[index] = BulkUploadItem(
                filename=filename,
                status="rejected",
                detail=validation_error,
            )
            continue

        fingerprint = compute_content_fingerprint(content)
        duplicate_filename = fingerprints.get(fingerprint) if fingerprint else None
        if duplicate_filename:
            results_by_index[index] = BulkUploadItem(
                filename=filename,
                status="duplicate",
                detail=f"Content matches existing file '{duplicate_filename}'",
            )
            continue

        try:
            stored_name = save_file(content, firm_id=current_user.firm_id)
        except StorageError:
            _log.exception("Storage write failed during bulk document upload")
            results_by_index[index] = BulkUploadItem(
                filename=filename,
                status="rejected",
                detail="Document storage is temporarily unavailable",
            )
            continue

        staged_uploads.append(
            (index, filename, stored_name, len(content), fingerprint)
        )
        if fingerprint:
            fingerprints[fingerprint] = sanitize_download_filename(filename)
        firm_doc_count += 1

    if staged_uploads:
        try:
            documents = repo.create_documents_batch(
                firm_id=current_user.firm_id,
                uploaded_by=current_user.id,
                uploads=[
                    (
                        sanitize_download_filename(filename),
                        stored_name,
                        size_bytes,
                        fingerprint,
                    )
                    for _, filename, stored_name, size_bytes, fingerprint in staged_uploads
                ],
            )
            db.commit()
        except IntegrityError:
            db.rollback()
            _log.exception("Integrity error during bulk document metadata save")
            for index, filename, stored_name, _, fingerprint in staged_uploads:
                _cleanup_uploaded_file(stored_name, current_user.firm_id)
                existing_document = (
                    repo.get_document_by_content_fingerprint(current_user.firm_id, fingerprint)
                    if fingerprint
                    else None
                )
                if existing_document:
                    results_by_index[index] = BulkUploadItem(
                        filename=filename,
                        status="duplicate",
                        detail=(
                            "Content matches existing file "
                            f"'{existing_document.original_filename}'"
                        ),
                    )
                else:
                    results_by_index[index] = BulkUploadItem(
                        filename=filename,
                        status="rejected",
                        detail="Batch metadata conflicted; no new documents were saved",
                    )
        except SQLAlchemyError:
            db.rollback()
            _log.exception("Database error during bulk document metadata save")
            for index, filename, stored_name, _, _ in staged_uploads:
                _cleanup_uploaded_file(stored_name, current_user.firm_id)
                results_by_index[index] = BulkUploadItem(
                    filename=filename,
                    status="rejected",
                    detail="Could not save document metadata; no new documents were saved",
                )
        else:
            for (index, filename, _, _, _), doc in zip(staged_uploads, documents):
                results_by_index[index] = BulkUploadItem(
                    filename=filename,
                    status="accepted",
                    document_id=doc.id,
                )
                background_tasks.add_task(run_ingestion, str(doc.id))
    else:
        db.commit()

    results: list[BulkUploadItem] = []
    for result in results_by_index:
        if result is None:
            raise RuntimeError("Bulk upload did not produce a result for every selected file")
        results.append(result)

    return BulkUploadResponse(
        results=results,
        uploaded=sum(result.status == "accepted" for result in results),
        duplicates=sum(result.status == "duplicate" for result in results),
        rejected=sum(result.status == "rejected" for result in results),
    )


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
