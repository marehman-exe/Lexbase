# Loads all config from .env â€” never hardcode secrets in source code.
# If a required variable is missing, the app refuses to start.

# Import Path to build the absolute path to the .env file reliably
from pathlib import Path
# Import BaseSettings, which reads values from environment variables and .env files
from pydantic_settings import BaseSettings

# Build the absolute path to the .env file sitting one folder above this file
_ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


# Settings class â€” every field here maps to an environment variable with the same name (uppercase)
class Settings(BaseSettings):
    # Connection string for the PostgreSQL database (required â€” app won't start without it)
    database_url: str
    # Secret key used to sign and verify JWT tokens (required â€” must be kept private)
    secret_key: str
    # Controls whether the app runs in development or production mode
    environment: str = "development"
    # Comma-separated list of allowed CORS origins.
    # Default covers the Vite dev server only.
    # In production set e.g. ALLOWED_ORIGINS=https://app.yourdomain.com
    allowed_origins: str = "http://localhost:5173"
    # Email address for the built-in super admin account (optional, created at startup)
    super_admin_email: str = ""
    # Password for the built-in super admin account (set this in .env, never in code)
    super_admin_password: str = ""
    # Optional local JSON file of one-time initial firm accounts. Passwords are
    # bcrypt-hashed into PostgreSQL; the file must stay outside version control.
    seed_users_file: str = ""

    # M5 â€” document ingestion
    # Directory where uploaded PDF files are stored on disk
    upload_dir: str = "uploads"
    # Maximum allowed file size for uploads, in megabytes
    max_file_size_mb: int = 25
    # Maximum number of pages accepted per uploaded document
    max_pages_per_doc: int = 800
    # Maximum number of documents a single firm can have in total
    max_docs_per_firm: int = 1000
    stuck_ingestion_timeout_minutes: int = 15

    # Database pooling and optional PostgreSQL TLS.
    db_pool_size: int = 5
    db_max_overflow: int = 10
    db_pool_recycle: int = 1800
    db_ssl_mode: str = ""
    db_ssl_root_cert: str = ""

    # Security and operational hardening
    trusted_proxy_cidrs: str = ""
    enable_api_docs: bool = False
    allow_ollama_in_production: bool = False
    allow_openrouter_fallback: bool = False

    # M6/M7 â€” search
    # Minimum cosine similarity (0â€“1) for a result to be considered relevant.
    # 0.60 suppresses weaker semantic matches rather than filling all result slots.
    # A bare keyword like "Faisalabad" with no legal context scores ~0.45 against
    # constituency-list chunks â€” blocked. A legal question about the same doc
    # scores ~0.65+ â€” passes.
    relevance_floor: float = 0.60

    # Minimum number of words in a query. Rejects single-word / non-question
    # lookups that can keyword-match without any legal intent.
    min_query_words: int = 3

    # M8 â€” generation
    # API key for the Groq LLM service (leave empty to disable Groq)
    groq_api_key: str = ""
    # API key for the OpenRouter LLM fallback service (leave empty to disable)
    openrouter_api_key: str = ""
    # Which LLM provider to use: "groq", "openrouter", or "ollama"
    llm_provider: str = "groq"
    # Groq model ID â€” must match a model your key can actually access.
    # openai/gpt-oss-20b confirmed working on this key. It is a reasoning model
    # (~20 reasoning tokens overhead) so max_tokens must be â‰¥ 200 to get output.
    # qwen/qwen3.8-27b also on this key but frequently over capacity.
    groq_model: str = "openai/gpt-oss-20b"
    # OpenRouter model ID â€” uses the provider/name format.
    # qwen/qwen3.8-27b:free is confirmed free and live on OpenRouter (capacity fallback).
    openrouter_model: str = "qwen/qwen3.8-27b:free"
    # Base URL for a locally-running Ollama server
    ollama_base_url: str = "http://localhost:11434"
    # Model to use when provider is "ollama" â€” must be pulled first: ollama pull llama3.1:8b
    ollama_model: str = "llama3.1:8b"
    summary_generation_timeout_seconds: float = 4.0

    # Tell pydantic-settings where to find the .env file to load values from
    class Config:
        env_file = str(_ENV_FILE)

    def validate_runtime_configuration(self) -> None:
        """Fail closed for unsafe or incomplete production configuration."""
        provider = self.llm_provider.strip().lower()

        if provider not in {"groq", "openrouter", "ollama", "disabled"}:
            raise ValueError("LLM_PROVIDER must be 'groq', 'openrouter', 'ollama', or 'disabled'")

        if self.environment.strip().lower() == "production":
            key_lower = self.secret_key.strip().lower()
            if len(self.secret_key.strip()) < 32 or key_lower.startswith(
                ("replace_", "change_me", "your_", "dev_", "test_", "secret")
            ):
                raise ValueError(
                    "Production SECRET_KEY must be a unique random value of at least 32 characters"
                )
            origins = [o.strip() for o in self.allowed_origins.split(",") if o.strip()]
            if not origins or any("*" in o for o in origins):
                raise ValueError("Production ALLOWED_ORIGINS must list explicit trusted origins")
            for origin in origins:
                if not origin.startswith(("https://", "http://")):
                    raise ValueError(
                        "Production ALLOWED_ORIGINS entries must be explicit http(s) origins"
                    )
            if any(
                marker in self.database_url.lower()
                for marker in ("replace_with_", "your_db_password", "your_db_user", "your_db_name")
            ):
                raise ValueError("Production DATABASE_URL cannot use placeholder credentials")
            if self.super_admin_password and self.super_admin_password.strip().lower().startswith(
                ("change", "replace", "your_", "password", "admin")
            ):
                raise ValueError("Production SUPER_ADMIN_PASSWORD cannot use a default placeholder")
            if provider == "ollama" and not self.allow_ollama_in_production:
                raise ValueError(
                    "Ollama is disabled in production unless ALLOW_OLLAMA_IN_PRODUCTION=true"
                )
            if provider == "groq" and (
                not self.groq_api_key.strip() or self.groq_api_key.startswith("your_")
            ):
                raise ValueError(
                    "GROQ_API_KEY is required in production when LLM_PROVIDER=groq "
                    "(or set LLM_PROVIDER=disabled)"
                )
            if provider == "openrouter" and (
                not self.openrouter_api_key.strip()
                or self.openrouter_api_key.startswith("your_")
            ):
                raise ValueError(
                    "OPENROUTER_API_KEY is required in production when LLM_PROVIDER=openrouter"
                )


# Create a single shared settings instance that the rest of the app imports
settings = Settings()
settings.validate_runtime_configuration()
