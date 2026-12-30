# Entry point — thin on purpose. Real logic lives in services/ and repositories/.

import asyncio
from contextlib import asynccontextmanager
import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text

from core.config import settings
from core.limiter import limiter
from core.security import redact_secrets
from db.session import engine
from services.document_storage import UPLOAD_DIR

_log = logging.getLogger(__name__)


async def _warm_ollama() -> None:
    """Warm up local Ollama model in dev/local mode without blocking server startup."""
    import httpx
    try:
        async with httpx.AsyncClient() as client:
            await client.post(
                f"{settings.ollama_base_url.rstrip('/')}/v1/chat/completions",
                json={
                    "model": settings.ollama_model,
                    "messages": [{"role": "user", "content": "hi"}],
                    "max_tokens": 1,
                    "keep_alive": "10m",
                },
                timeout=60,
            )
        _log.info("Ollama warm-up complete: %s is loaded", settings.ollama_model)
    except Exception as exc:
        _log.warning("Ollama warm-up skipped (%s).", redact_secrets(str(exc)))


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: ensure local upload directory if local mode; warm Ollama only when active."""
    if settings.document_storage_backend == "local":
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    is_prod = settings.environment.strip().lower() == "production"
    if settings.llm_provider.strip().lower() == "ollama" or (
        not is_prod and settings.ollama_base_url.strip()
    ):
        asyncio.create_task(_warm_ollama())
    yield


from api.admin import router as admin_router
from api.auth import router as auth_router
from api.chat_history import router as chat_history_router
from api.documents import router as documents_router
from api.generate import router as generate_router
from api.search import router as search_router
from api.suggestions import router as suggestions_router
from api.users import router as users_router

_show_docs = (
    settings.environment.strip().lower() != "production" or settings.enable_api_docs
)

app = FastAPI(
    title="LexBase API",
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/docs" if _show_docs else None,
    redoc_url="/redoc" if _show_docs else None,
    openapi_url="/openapi.json" if _show_docs else None,
)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

_allowed_origins = [o.strip() for o in settings.allowed_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    expose_headers=["X-Request-ID"],
)


@app.middleware("http")
async def request_context_and_security_headers(request: Request, call_next):
    raw_id = request.headers.get("X-Request-ID", "").strip()
    request_id = raw_id[:64] if raw_id else str(uuid.uuid4())
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/auth"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    request_id = getattr(request.state, "request_id", "unknown")
    _log.error(
        "Unhandled error request_id=%s path=%s detail=%s",
        request_id,
        request.url.path,
        redact_secrets(repr(exc)),
    )
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "request_id": request_id},
    )


app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(users_router)
app.include_router(documents_router)
app.include_router(search_router)
app.include_router(generate_router)
app.include_router(suggestions_router)
app.include_router(chat_history_router)


@app.get("/health")
def health_check():
    """Liveness + basic DB reachability without exposing connection strings or hostnames."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False
    return {
        "service": "ok" if db_ok else "degraded",
        "database": "reachable" if db_ok else "unreachable",
    }


@app.get("/ready")
def readiness_check():
    """Readiness check verifying DB connectivity, pgvector extension, and storage config."""
    db_ok = False
    pgvector_ok = False
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            db_ok = True
            row = conn.execute(
                text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")
            ).first()
            pgvector_ok = row is not None
    except Exception:
        db_ok = False

    storage_ok = settings.document_storage_backend == "local" or bool(
        settings.document_s3_bucket.strip()
    )
    ready = db_ok and pgvector_ok and storage_ok
    payload = {
        "ready": ready,
        "database": "reachable" if db_ok else "unreachable",
        "pgvector": "enabled" if pgvector_ok else "missing",
        "storage": "configured" if storage_ok else "misconfigured",
    }
    return JSONResponse(status_code=200 if ready else 503, content=payload)
