# seed.py — creates the Super Admin; safe to run twice

# os and sys used to add the backend directory to the Python import path
import os
import sys
import uuid
import json
from pathlib import Path

# Ensure the backend package root is on sys.path so local imports resolve
sys.path.insert(0, os.path.dirname(__file__))

# passlib CryptContext for bcrypt password hashing without importing core.security
from passlib.context import CryptContext
# SQLAlchemy Session type used for the database insert
from sqlalchemy.orm import Session

# Application settings loaded from the .env file
from core.config import settings
# Database session factory for opening a connection to the database
from db.session import SessionLocal
# ORM User model and the UserRole enum for creating the admin account
from models.orm import Firm, User, UserRole

# Password hashing context configured to use bcrypt as the sole scheme
_pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")


_PLACEHOLDER_PASSWORD_PREFIXES = ("change", "replace", "your_", "password", "admin")


def _remove_json_comments(source: str) -> str:
    """Remove JSONC comments while preserving comment markers inside strings."""
    out = []
    i = 0
    in_string = False
    escaped = False
    while i < len(source):
        ch = source[i]
        if in_string:
            out.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            i += 1
            continue
        if ch == '"':
            in_string = True
            out.append(ch)
            i += 1
        elif source.startswith("//", i):
            end = source.find("\n", i)
            if end == -1:
                break
            out.append("\n")
            i = end + 1
        elif source.startswith("/*", i):
            end = source.find("*/", i + 2)
            if end == -1:
                raise ValueError("Unterminated block comment")
            out.extend("\n" for c in source[i:end + 2] if c == "\n")
            i = end + 2
        else:
            out.append(ch)
            i += 1
    if in_string:
        raise ValueError("Unterminated JSON string")
    return "".join(out)


def _validate_production_password(password: str, setting_name: str) -> None:
    if settings.environment.strip().lower() != "production":
        return
    if (
        len(password) < 12
        or password.strip().lower().startswith(_PLACEHOLDER_PASSWORD_PREFIXES)
        or not any(char.isupper() for char in password)
        or not any(char.islower() for char in password)
        or not any(char.isdigit() for char in password)
        or not any(not char.isalnum() for char in password)
    ):
        raise SystemExit(
            f"Production {setting_name} must be at least 12 characters, use mixed character types, "
            "and not be a placeholder"
        )


# Create the Super Admin user if it does not already exist
def seed() -> None:
    # Read from settings (loaded from .env) rather than raw os.environ
    email = settings.super_admin_email
    password = settings.super_admin_password

    # Abort early with a clear message if the credentials are missing from .env
    if not email or not password:
        raise SystemExit("SUPER_ADMIN_EMAIL and SUPER_ADMIN_PASSWORD must be set in .env")
    _validate_production_password(password, "SUPER_ADMIN_PASSWORD")

    # Open a database session for the seed operation
    db: Session = SessionLocal()
    try:
        # Check whether the Super Admin email already exists in the users table
        existing = db.query(User).filter(User.email == email.lower()).first()
        if existing:
            # Idempotent — but abort if the existing user is not a Super Admin.
            # This catches the case where the admin email was accidentally used
            # for a Lawyer or other role, which would be a misconfiguration.
            if existing.role != UserRole.SUPER_ADMIN:
                raise SystemExit(
                    f"ERROR: {email} already exists but has role '{existing.role.value}', "
                    f"not 'super_admin'. Fix the email in .env or the database."
                )
            # Super Admin already exists — nothing to do, exit cleanly
            print(f"Super Admin already exists — skipping: {email}")
            return

        # Build the Super Admin user row with no firm affiliation
        admin = User(
            id=uuid.uuid4(),
            email=email.lower(),
            # Hash the password from settings before storing it
            password_hash=_pwd.hash(password),
            role=UserRole.SUPER_ADMIN,
            firm_id=None,   # Super Admin belongs to no firm — never assigned a firm_id
            is_active=True,
            # Super Admin does not need to change password on first login
            must_change_pw=False,
        )
        db.add(admin)
        db.commit()
        print(f"Super Admin created: {email}")
    finally:
        # Always close the database session even if an exception occurred
        db.close()


def seed_users_file() -> None:
    """Import explicitly configured local accounts; passwords are stored only as bcrypt hashes."""
    raw_path = settings.seed_users_file.strip()
    if not raw_path:
        return
    path = Path(raw_path).expanduser()
    if not path.is_absolute():
        path = Path(__file__).resolve().parent / path
    if not path.is_file():
        raise SystemExit(f"SEED_USERS_FILE does not exist: {path}")
    try:
        entries = json.loads(_remove_json_comments(path.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        raise SystemExit(f"Cannot read SEED_USERS_FILE: {exc.__class__.__name__}")
    if not isinstance(entries, list):
        raise SystemExit("Seed users file must contain a JSON array")

    db: Session = SessionLocal()
    created = 0
    try:
        for index, item in enumerate(entries):
            if not isinstance(item, dict):
                raise SystemExit(f"Seed entry {index + 1} must be an object")
            email = str(item.get("email", "")).strip().lower()
            password = str(item.get("password", ""))
            role_value = str(item.get("role", "")).strip().lower()
            firm_name = str(item.get("firm_name", "")).strip()
            if not email or "@" not in email or not password:
                raise SystemExit(f"Seed entry {index + 1} requires a valid email and password")
            _validate_production_password(password, f"seed password for entry {index + 1}")
            try:
                role = UserRole(role_value)
            except ValueError:
                raise SystemExit(f"Seed entry {index + 1} has an unsupported role")
            if role == UserRole.SUPER_ADMIN:
                raise SystemExit("SEED_USERS_FILE cannot create or change Super Admin accounts")
            existing = db.query(User).filter(User.email == email).first()
            if existing:
                print(f"Seed account already exists; skipped: {email}")
                continue
            if role == UserRole.LAWYER:
                if not firm_name:
                    raise SystemExit(f"Seed entry {index + 1}: lawyer requires firm_name")
                firm = db.query(Firm).filter(Firm.name == firm_name).first()
                if not firm:
                    firm = Firm(name=firm_name, is_active=True)
                    db.add(firm)
                    db.flush()
                firm_id = firm.id
            else:
                if not firm_name:
                    raise SystemExit(f"Seed entry {index + 1}: associate/paralegal requires firm_name")
                firm = db.query(Firm).filter(Firm.name == firm_name).first()
                if not firm:
                    raise SystemExit(f"Seed entry {index + 1}: firm_name must match an existing firm")
                firm_id = firm.id
            db.add(User(
                id=uuid.uuid4(), email=email, password_hash=_pwd.hash(password),
                role=role, firm_id=firm_id, is_active=True, must_change_pw=True,
            ))
            created += 1
        db.commit()
        print(f"Seed users complete: {created} account(s) created")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


# Allow running this file directly: python seed.py
if __name__ == "__main__":
    seed()
    seed_users_file()
