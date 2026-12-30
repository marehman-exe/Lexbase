"""Firm-scoped local PDF storage with path traversal protection."""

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
    """Raised when local document persistence fails."""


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
    """Validate a firm-scoped or legacy UUID PDF key and enforce ownership."""
    if not key or "\x00" in key or "\\" in key or key.startswith("/"):
        raise ValueError("Invalid document storage key")
    posix = PurePosixPath(key)
    if ".." in posix.parts or posix.is_absolute():
        raise ValueError("Invalid document storage key")
    if not (_FIRM_SCOPED_KEY_RE.match(key) or _UUID_PDF_RE.match(key)):
        raise ValueError("Invalid document storage key")
    if expected_firm_id is not None and "/" in key:
        firm_str = str(expected_firm_id).strip()
        if not firm_str or key.split("/", 1)[0].lower() != firm_str.lower():
            raise PermissionError("Storage key does not belong to the authenticated firm")
    return key


def _validate_key(key: str) -> str:
    """Backward-compatible validation alias."""
    return validate_storage_key(key)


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
    firm_uuid = str(uuid.UUID(firm_str))
    key = f"{firm_uuid}/{uuid.uuid4()}.pdf"
    path = _resolve_local_path(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        path.write_bytes(content)
    except OSError as exc:
        raise StorageError("Failed to store document on local disk") from exc
    return key


def read_document(key: str, expected_firm_id: object | None = None) -> bytes:
    """Read a PDF from local disk after validating key and firm ownership."""
    path = _resolve_local_path(validate_storage_key(key, expected_firm_id))
    if not path.exists():
        raise FileNotFoundError("Document file not found on storage")
    return path.read_bytes()


def stream_document(
    key: str,
    expected_firm_id: object | None = None,
    chunk_size: int = 64 * 1024,
) -> Iterator[bytes]:
    """Stream a local PDF without buffering the whole file."""
    path = _resolve_local_path(validate_storage_key(key, expected_firm_id))
    if not path.exists():
        raise FileNotFoundError("Document file not found on storage")

    def _local_iter() -> Iterator[bytes]:
        with path.open("rb") as handle:
            while chunk := handle.read(chunk_size):
                yield chunk

    return _local_iter()


def document_exists(key: str, expected_firm_id: object | None = None) -> bool:
    """Check whether a validated local document file exists."""
    return _resolve_local_path(validate_storage_key(key, expected_firm_id)).exists()


def delete_document_file(key: str, expected_firm_id: object | None = None) -> None:
    """Delete a validated local document file; ignore already-missing files."""
    try:
        _resolve_local_path(validate_storage_key(key, expected_firm_id)).unlink()
    except FileNotFoundError:
        pass
