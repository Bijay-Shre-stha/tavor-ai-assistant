from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All configuration comes from environment variables or `.env` (see `.env.example`)."""

    # env_ignore_empty: a blank line like `SIMILARITY_THRESHOLD=` falls back to the default below.
    model_config = SettingsConfigDict(env_file=".env", env_ignore_empty=True, extra="ignore")

    ollama_host: str = "http://localhost:11434"
    ollama_model: str = "gemma3:4b"
    ollama_timeout: float = 120.0

    embedding_model: str = "intfloat/multilingual-e5-small"
    documents_dir: Path = Path("documents")
    storage_dir: Path = Path("storage")

    # Candidates taken from EACH language (en, he) before the LLM sees them: 4 -> 8 passages.
    top_k_per_language: int = 4
    # Off-topic floor on the top retrieval score. 0.0 = disabled until calibrated (plan Phase 7).
    similarity_threshold: float = 0.0


settings = Settings()
