from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All configuration comes from environment variables or `.env` (see `.env.example`)."""

    # env_ignore_empty: a blank line like `SIMILARITY_THRESHOLD=` falls back to the default below.
    model_config = SettingsConfigDict(env_file=".env", env_ignore_empty=True, extra="ignore")

    ollama_host: str = "http://localhost:11434"
    ollama_model: str = "qwen3:4b"
    ollama_timeout: float = 300.0  # per LLM call. Under the Docker CPU cap a whole answer (two calls) took 61-129 s; queued requests wait longer

    embedding_model: str = "intfloat/multilingual-e5-small"
    documents_dir: Path = Path("documents")
    storage_dir: Path = Path("storage")

    # Candidates taken from EACH language (en, he) before the LLM sees them: 4 -> 8 passages.
    top_k_per_language: int = 4
    # Off-topic floor on the top retrieval score: below it, abstain without calling the LLM.
    # Calibrated with scripts/calibrate_threshold.py: lowest answerable 0.806, so 0.78 never blocks one
    # (docs/results.md "Similarity floor"). Permissive on purpose: the LLM still judges everything above it.
    similarity_threshold: float = 0.78


settings = Settings()
