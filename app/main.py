import logging
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI

from app.api.routes import router
from app.core.config import settings
from app.services.qa_service import get_qa_service

log = logging.getLogger("tavor")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Fail fast: a missing or mismatched index stops startup with "run build_index.py".
    qa = get_qa_service()
    qa.store.search("warm-up", 1)  # load the embedding model now, not on the first request
    _check_ollama()
    yield


def _check_ollama() -> None:
    """Warn (don't fail) if Ollama or the model is missing: Ollama may still be starting."""
    try:
        tags = httpx.get(f"{settings.ollama_host}/api/tags", timeout=5).json()
        names = {m["name"] for m in tags.get("models", [])}
        if settings.ollama_model not in names and f"{settings.ollama_model}:latest" not in names:
            log.warning("Ollama model %s is not pulled. Run: ollama pull %s", settings.ollama_model, settings.ollama_model)
            return
        # A request with no prompt loads the model into memory, so the first question doesn't wait for it.
        httpx.post(f"{settings.ollama_host}/api/generate", json={"model": settings.ollama_model}, timeout=settings.ollama_timeout)
    except (httpx.HTTPError, ValueError):
        log.warning("Ollama is not reachable at %s. /ask will return 503 until it is.", settings.ollama_host)


app = FastAPI(
    title="Tavor AI",
    description="Answers questions from the Tavor Trail Gear help centre.",
    lifespan=lifespan,
)
app.include_router(router)
