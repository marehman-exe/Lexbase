# session.py — engine and session factory with connection-pool and TLS options

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from core.config import settings


def _build_connect_args() -> dict:
    connect_args: dict[str, str] = {}
    if settings.db_ssl_mode.strip():
        connect_args["sslmode"] = settings.db_ssl_mode.strip()
    if settings.db_ssl_root_cert.strip():
        connect_args["sslrootcert"] = settings.db_ssl_root_cert.strip()
    return connect_args


engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_size=max(1, settings.db_pool_size),
    max_overflow=max(0, settings.db_max_overflow),
    pool_recycle=max(60, settings.db_pool_recycle),
    connect_args=_build_connect_args(),
)

SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)


def get_db():
    """FastAPI dependency — yields a session and closes it after the request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
