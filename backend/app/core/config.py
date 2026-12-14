import re
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


# Absolute path to the backend directory
BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application environment
    ENVIRONMENT: Literal["development", "testing", "production"] = "development"
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    # Database
    DATABASE_URL: str

    # Security
    SECRET_KEY: SecretStr = Field(min_length=32)
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=30, gt=0)
    JWT_ALGORITHM: Literal["HS256", "HS384", "HS512"] = "HS256"

    # LLM configuration
    LLM_PROVIDER: Literal["ollama"] = "ollama"
    LLM_MODEL: str = "llama3.2"
    OLLAMA_BASE_URL: str = "http://localhost:11434"

    # Embeddings
    EMBEDDING_MODEL: str = "sentence-transformers/all-MiniLM-L6-v2"

    # Vector database
    CHROMA_PERSIST_DIRECTORY: Path = BACKEND_DIR / "storage" / "chroma"

    # File uploads
    MAX_UPLOAD_MB: int = Field(default=100, gt=0)
    UPLOAD_DIRECTORY: Path = BACKEND_DIR / "storage" / "uploads"

    # CORS
    CORS_ALLOWED_ORIGINS: list[str] = Field(default_factory=list)

    # Retrieval configuration
    RETRIEVAL_TOP_K: int = Field(default=5, gt=0)
    RETRIEVAL_SIMILARITY_THRESHOLD: float = Field(
        default=0.7,
        ge=0.0,
        le=1.0,
    )

    # Database connection pool (applied to PostgreSQL only)
    DB_POOL_SIZE: int = Field(default=5, gt=0)
    DB_MAX_OVERFLOW: int = Field(default=10, ge=0)
    DB_POOL_RECYCLE_SECONDS: int = Field(default=1800, gt=0)
    DB_CONNECT_TIMEOUT_SECONDS: int = Field(default=10, gt=0)

    # Seller details printed on quotations. Set them in .env; they are never guessed.
    COMPANY_NAME: str = ""
    COMPANY_ADDRESS: str = ""
    COMPANY_GSTIN: str = ""
    # The catalogs have no GST column. This rate is used for lines whose product has none.
    # Leave unset to force the admin to enter a rate on each line.
    DEFAULT_GST_RATE: Decimal | None = Field(default=None, ge=0, le=100)
    QUOTATION_VALID_DAYS: int = Field(default=15, gt=0)
    QUOTATION_TERMS: str = ""

    @field_validator("COMPANY_GSTIN", mode="after")
    @classmethod
    def check_company_gstin(cls, value: str) -> str:
        value = value.strip().upper()
        if value and not re.fullmatch(r"\d{2}[A-Z]{5}\d{4}[A-Z][A-Z\d]Z[A-Z\d]", value):
            raise ValueError("COMPANY_GSTIN must be 15 characters in the standard GSTIN format")
        return value

    # Resolve relative directory paths against backend/
    @field_validator(
        "CHROMA_PERSIST_DIRECTORY",
        "UPLOAD_DIRECTORY",
        mode="before",
    )
    @classmethod
    def resolve_backend_paths(cls, value: str | Path) -> Path:
        path = Path(value).expanduser()

        if not path.is_absolute():
            path = BACKEND_DIR / path

        return path


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()