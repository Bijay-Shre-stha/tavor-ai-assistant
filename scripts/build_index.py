"""Build the search index: python scripts/build_index.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # so `app` imports when run as a script

from app.core.config import settings  # noqa: E402
from app.ingestion.indexer import build_index  # noqa: E402

if __name__ == "__main__":
    count = build_index(settings.documents_dir, settings.storage_dir, settings.embedding_model)
    print(f"Indexed {count} chunks with {settings.embedding_model} into {settings.storage_dir}/")
