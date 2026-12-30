# security.py — password hashing, JWT primitives, secret redaction, and auth dependencies
# No business logic here — only the cryptographic and identity-verification operations.

from datetime import datetime, timedelta, timezone
import re
from typing import Any
import uuid as _uuid

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from core.config import settings
from db.session import get_db
from models.orm import Firm, User, UserRole

_pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")

_SECRET_PATTERNS = (
    (re.compile(r"Bearer\s+[A-Za-z0-9\-_\.]+", re.IGNORECASE), "Bearer [REDACTED]"),
    (re.compile(r"postgres(?:ql)?://[^\s'\"]+", re.IGNORECASE), "postgresql://[REDACTED]"),
    (re.compile(r"\bgsk_[A-Za-z0-9_]+"), "gsk_[REDACTED]"),
    (re.compile(r"\bsk-or-[A-Za-z0-9\-_]+"), "sk-or-[REDACTED]"),
    (re.compile(r"X-Amz-Signature=[A-Za-z0-9]+", re.IGNORECASE), "X-Amz-Signature=[REDACTED]"),
)


def redact_secrets(text: str) -> str:
    """Scrub API keys, tokens, and DB connection URLs before writing logs or errors."""
    if not text:
        return ""
    masked = text
    for secret_val in (
        settings.secret_key,
        settings.groq_api_key,
        settings.openrouter_api_key,
        settings.database_url,
        settings.super_admin_password,
    ):
        if secret_val and len(secret_val) >= 6:
            masked = masked.replace(secret_val, "[REDACTED]")
    for pattern, replacement in _SECRET_PATTERNS:
        masked = pattern.sub(replacement, masked)
    return masked


# ── passwords ──────────────────────────────────────────────────────────────

def hash_password(plain: str) -> str:
    """Return bcrypt hash of plain-text password."""
    return _pwd.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    """Return True if plain matches the stored hash."""
    return _pwd.verify(plain, hashed)


# ── JWT ────────────────────────────────────────────────────────────────────

_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 15
REFRESH_TOKEN_EXPIRE_DAYS = 7


def create_access_token(data: dict[str, Any]) -> str:
    """Issue a signed access token that expires in 15 minutes."""
    payload = data.copy()
    payload["exp"] = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    payload["type"] = "access"
    return jwt.encode(payload, settings.secret_key, algorithm=_ALGORITHM)


def create_refresh_token(data: dict[str, Any]) -> str:
    """Issue a signed refresh token that expires in 7 days."""
    payload = data.copy()
    payload["exp"] = datetime.now(timezone.utc) + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
    payload["type"] = "refresh"
    return jwt.encode(payload, settings.secret_key, algorithm=_ALGORITHM)


def decode_token(token: str) -> dict[str, Any]:
    """
    Verify signature and expiry. Raise JWTError if either fails.
    Returns the decoded payload dict.
    """
    return jwt.decode(token, settings.secret_key, algorithms=[_ALGORITHM])


# ── FastAPI dependencies ───────────────────────────────────────────────────

_oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")


def is_user_and_firm_active(db: Session, user: User) -> bool:
    """Ensure both the user account and (when applicable) their firm are active."""
    if not user.is_active:
        return False
    if user.firm_id is None:
        return user.role == UserRole.SUPER_ADMIN
    firm = db.query(Firm).filter(Firm.id == user.firm_id).first()
    return bool(firm and firm.is_active)


def get_current_user(
    token: str = Depends(_oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    """
    FastAPI dependency — resolves the current user from the Bearer token.
    Raises 401 for any token problem. Raises 403 for inactive accounts or suspended firms.
    """
    credentials_exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_token(token)
        if payload.get("type") != "access":
            raise credentials_exc
        user_id = payload.get("user_id")
        if not user_id:
            raise credentials_exc
        user_uuid = _uuid.UUID(str(user_id))
    except (JWTError, ValueError, TypeError):
        raise credentials_exc

    user = db.query(User).filter(User.id == user_uuid).first()
    if not user:
        raise credentials_exc
    if not is_user_and_firm_active(db, user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account inactive")
    return user


def get_current_user_optional(
    token: str = Depends(OAuth2PasswordBearer(tokenUrl="/auth/token", auto_error=False)),
    db: Session = Depends(get_db),
) -> User | None:
    """Like get_current_user but returns None instead of raising 401."""
    if not token:
        return None
    try:
        payload = decode_token(token)
        if payload.get("type") != "access":
            return None
        user_id = payload.get("user_id")
        if not user_id:
            return None
        user_uuid = _uuid.UUID(str(user_id))
        user = db.query(User).filter(User.id == user_uuid).first()
        if not user or not is_user_and_firm_active(db, user):
            return None
        return user
    except (JWTError, ValueError, TypeError):
        return None


def require_role(*roles: UserRole):
    """
    Returns a dependency that enforces one of the given roles.
    Usage: Depends(require_role(UserRole.LAWYER, UserRole.SUPER_ADMIN))
    """
    def _check(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )
        return current_user
    return _check
