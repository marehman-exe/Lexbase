"""Private document storage adapters for local development and AWS S3."""

from collections.abc import Iterator
from pathlib import Path, PurePosixPath
import re
import uuid

from core.config import settings

UPLOAD_DIR = Path(__file__).resolve().parent.parent / settings.upload_dir

_UUID_PDF_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\.pdf$",
    re.IGNORECASE,
)
_FIRM_SCOPED_KEY_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/"
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\.pdf$",
    re.IGNORECASE,
)


class StorageError(RuntimeError):
    """Raised when document persistence or retrieval fails."""


def _ensure_local_upload_dir() -> Path:
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    return UPLOAD_DIR


def sanitize_download_filename(filename: str) -> str:
    """Strip path segments, quotes, and control characters for Content-Disposition."""
    base = Path(filename or "document.pdf").name
    cleaned = re.sub(r'[\x00-\x1f\x7f"\\;]', "_", base).strip()
    if not cleaned:
        return "document.pdf"
    if not cleaned.lower().endswith(".pdf"):
        cleaned = f"{cleaned}.pdf"
    return cleaned[:200]


def validate_storage_key(key: str, expected_firm_id: object | None = None) -> str:
    """
    Validate an internally generated storage key and optionally enforce firm ownership.

    Supports:
      - Firm-scoped keys: "<firm_uuid>/<doc_uuid>.pdf"
      - Legacy local keys: "<doc_uuid>.pdf"
    """
    if not key or "\x00" in key or "\\" in key or key.startswith("/"):
        raise ValueError("Invalid document storage key")

    posix = PurePosixPath(key)
    if ".." in posix.parts or posix.is_absolute():
        raise ValueError("Invalid document storage key")

    if not (_FIRM_SCOPED_KEY_RE.match(key) or _UUID_PDF_RE.match(key)):
        raise ValueError("Invalid document storage key")

    if expected_firm_id is not None:
        firm_str = str(expected_firm_id).strip()
        if not firm_str:
            raise ValueError("Firm ID is required for storage access")
        if "/" in key:
            key_firm = key.split("/", 1)[0]
            if key_firm.lower() != firm_str.lower():
                raise PermissionError("Storage key does not belong to the authenticated firm")
        elif settings.document_storage_backend == "s3":
            raise PermissionError("S3 storage requires firm-scoped object keys")

    return key


# Backward-compatible alias used in existing code/tests
def _validate_key(key: str) -> str:
    return validate_storage_key(key)


def build_s3_object_key(key: str) -> str:
    """Combine configured S3 prefix with a validated relative document key."""
    prefix = settings.document_s3_prefix.strip("/")
    return f"{prefix}/{key}" if prefix else key


def _s3_client():
    import boto3

    region = settings.aws_region.strip() or None
    return boto3.client("s3", region_name=region)


def _resolve_local_path(key: str) -> Path:
    base_dir = _ensure_local_upload_dir().resolve()
    candidate = (base_dir / key).resolve()
    if not candidate.is_relative_to(base_dir):
        raise ValueError("Invalid local document path")
    if not candidate.exists() and "/" not in key:
        fallback = (base_dir / Path(key).name).resolve()
        if fallback.is_relative_to(base_dir):
            return fallback
    return candidate


def save_document(content: bytes, firm_id: object) -> str:
    """Persist PDF bytes under a server-generated firm-scoped UUID key."""
    firm_str = str(firm_id or "").strip()
    if not firm_str:
        raise ValueError("firm_id is required to store a document")
    # Validate firm_id is a valid UUID to prevent arbitrary key prefixes.
    firm_uuid = str(uuid.UUID(firm_str))
    key = f"{firm_uuid}/{uuid.uuid4()}.pdf"

    if settings.document_storage_backend == "s3":
        try:
            put_kwargs = {
                "Bucket": settings.document_s3_bucket,
                "Key": build_s3_object_key(key),
                "Body": content,
                "ContentType": "application/pdf",
            }
            kms_key = settings.document_s3_kms_key_id.strip()
            if kms_key:
                put_kwargs["ServerSideEncryption"] = "aws:kms"
                put_kwargs["SSEKMSKeyId"] = kms_key
            else:
                put_kwargs["ServerSideEncryption"] = "AES256"
            _s3_client().put_object(**put_kwargs)
            return key
        except Exception as exc:
            raise StorageError("Failed to store document in object storage") from exc

    local_path = _resolve_local_path(key)
    local_path.parent.mkdir(parents=True, exist_ok=True)
    local_path.write_bytes(content)
    return key


def read_document(key: str, expected_firm_id: object | None = None) -> bytes:
    """Read raw PDF bytes from S3 or local disk after validating key and firm ownership."""
    key = validate_storage_key(key, expected_firm_id=expected_firm_id)
    if settings.document_storage_backend == "s3":
        try:
            response = _s3_client().get_object(
                Bucket=settings.document_s3_bucket,
                Key=build_s3_object_key(key),
            )
            return response["Body"].read()
        except Exception as exc:
            raise StorageError("Failed to read document from object storage") from exc

    path = _resolve_local_path(key)
    if not path.exists():
        raise FileNotFoundError("Document file not found on storage")
    return path.read_bytes()


def stream_document(
    key: str,
    expected_firm_id: object | None = None,
    chunk_size: int = 64 * 1024,
) -> Iterator[bytes]:
    """Stream PDF bytes in chunks for HTTP responses without buffering large files."""
    key = validate_storage_key(key, expected_firm_id=expected_firm_id)
    if settings.document_storage_backend == "s3":
        try:
            response = _s3_client().get_object(
                Bucket=settings.document_s3_bucket,
                Key=build_s3_object_key(key),
            )
            body = response["Body"]
        except Exception as exc:
            raise StorageError("Failed to retrieve document from object storage") from exc

        def _s3_iter() -> Iterator[bytes]:
            try:
                for chunk in body.iter_chunks(chunk_size=chunk_size):
                    if chunk:
                        yield chunk
            finally:
                body.close()

        return _s3_iter()

    path = _resolve_local_path(key)
    if not path.exists():
        raise FileNotFoundError("Document file not found on storage")

    def _local_iter() -> Iterator[bytes]:
        with path.open("rb") as handle:
            while True:
                chunk = handle.read(chunk_size)
                if not chunk:
                    break
                yield chunk

    return _local_iter()


def document_exists(key: str, expected_firm_id: object | None = None) -> bool:
    """Check whether a validated document object exists in storage."""
    key = validate_storage_key(key, expected_firm_id=expected_firm_id)
    if settings.document_storage_backend == "s3":
        try:
            _s3_client().head_object(
                Bucket=settings.document_s3_bucket,
                Key=build_s3_object_key(key),
            )
            return True
        except Exception:
            return False
    return _resolve_local_path(key).exists()


def delete_document_file(key: str, expected_firm_id: object | None = None) -> None:
    """Delete a PDF object from S3 or local disk. Ignores already-missing files."""
    key = validate_storage_key(key, expected_firm_id=expected_firm_id)
    if settings.document_storage_backend == "s3":
        try:
            _s3_client().delete_object(
                Bucket=settings.document_s3_bucket,
                Key=build_s3_object_key(key),
            )
            return
        except Exception as exc:
            raise StorageError("Failed to delete document from object storage") from exc

    try:
        path = _resolve_local_path(key)
        path.unlink()
    except FileNotFoundError:
        pass


def generate_presigned_download_url(
    key: str,
    original_filename: str,
    download: bool = False,
    expected_firm_id: object | None = None,
    expires_seconds: int | None = None,
) -> str:
    """
    Generate a short-lived SigV4 presigned URL for private S3 access.
    Must ONLY be called after authentication and firm ownership checks.
    """
    if settings.document_storage_backend != "s3":
        raise StorageError("Presigned URLs are only available when S3 storage is enabled")

    key = validate_storage_key(key, expected_firm_id=expected_firm_id)
    ttl = expires_seconds or settings.document_presigned_url_ttl_seconds
    ttl = max(15, min(int(ttl), 300))

    safe_name = sanitize_download_filename(original_filename)
    disposition = "attachment" if download else "inline"

    try:
        return _s3_client().generate_presigned_url(
            "get_object",
            Params={
                "Bucket": settings.document_s3_bucket,
                "Key": build_s3_object_key(key),
                "ResponseContentType": "application/pdf",
                "ResponseContentDisposition": f'{disposition}; filename="{safe_name}"',
            },
            ExpiresIn=ttl,
        )
    except Exception as exc:
        raise StorageError("Failed to generate document access URL") from exc
