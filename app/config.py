import os
from pathlib import Path
from typing import List, Optional
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    # Gemini OpenAI-Compatible Configuration
    GEMINI_API_KEY: str = ""
    Gemini_API_KEY: str = ""  # Support alternate case in .env
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_FALLBACK_MODEL: str = "gemini-3.8-flash"
    GEMINI_BASE_URL: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    
    # Embedding & Reranker Models
    EMBEDDING_MODEL_NAME: str = "BAAI/bge-base-en-v1.5"
    RERANKER_MODEL_NAME: str = "BAAI/bge-reranker-base"
    RERANKER_FALLBACK_MODEL_NAME: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"

    # RAG Search Hyperparameters
    RELEVANCE_THRESHOLD: float = 0.15
    TOP_K_RETRIEVAL: int = 20
    TOP_K_RERANK: int = 4  # Top 4 chunks in context for quota efficiency
    DENSE_TOP_K: int = 40  # Candidates taken from the FAISS dense search
    SPARSE_TOP_K: int = 40  # Candidates taken from the BM25 sparse search
    RRF_K: int = 60
    MAX_TOKENS: int = 600  # Strict quota cap on generation length
    MAX_CHUNKS_PER_ARTICLE: int = 2  # Cap chunks sharing a title after reranking

    # Quota protection
    QUERY_CACHE_CAPACITY: int = 200  # In-memory LRU cache entries for repeated queries

    # Entity guard: refuse designators (e.g. "Luna 47") absent from the context
    ENTITY_CHECK_ENABLED: bool = True

    # Paths
    DATA_DIR: Path = ROOT_DIR / "data" / "orbitarium"
    CONFIG_DIR: Path = ROOT_DIR / "config"
    STATIC_DIR: Path = ROOT_DIR / "static"

    # Domain configuration (defaults to the bundled Orbitarium domain)
    DOMAIN_FILE: str = "config/domain.orbitarium.yaml"

    # Metadata field used for optional year-range filtering
    YEAR_FIELD: str = "year"

    # API Server & Quota Protection Settings
    HOST: str = "0.0.0.0"
    PORT: int = 7860
    RATE_LIMIT_GLOBAL: str = "9/minute"  # Global limiter under 10 requests/min
    RATE_LIMIT_DAILY: str = "30/day"     # Per-IP daily cap 30
    MAX_INPUT_LENGTH: int = 500

    # CORS: comma-separated list of browser origins allowed to call the API
    CORS_ORIGINS: str = (
        "http://localhost:5173,http://127.0.0.1:5173,"
        "https://fredrikhirsch.github.io"
    )

    # Hugging Face Space Detection
    SPACE_ID: str = ""

    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore"
    )

    @property
    def active_gemini_key(self) -> str:
        """Returns the active Gemini API key from environment or settings."""
        key = (
            self.GEMINI_API_KEY
            or self.Gemini_API_KEY
            or os.environ.get("GEMINI_API_KEY", "")
            or os.environ.get("Gemini_API_KEY", "")
        )
        return key.strip()

    @property
    def cors_origins(self) -> List[str]:
        """Parse CORS_ORIGINS (comma-separated) into a list of origins."""
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def is_space(self) -> bool:
        return bool(os.environ.get("SPACE_ID") or self.SPACE_ID)

    @property
    def is_offline_mode(self) -> bool:
        # Offline dev mode is strictly disabled when SPACE_ID is set (HF Space environment)
        if self.is_space:
            return False
        # In local development, offline mode is enabled ONLY when no key is set
        return not bool(self.active_gemini_key)


settings = Settings()
