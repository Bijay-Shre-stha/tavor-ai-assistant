import json
import os
from dataclasses import asdict
from pathlib import Path

import numpy as np

from app.ingestion.chunker import chunk_documents
from app.ingestion.loader import load_documents
from app.retrieval.embeddings import embed

VECTORS = "vectors.npy"
CHUNKS = "chunks.json"


def build_index(documents_dir: Path, storage_dir: Path, model_name: str) -> int:
    """Chunk and embed every document, then save vectors.npy + chunks.json. Returns the chunk count."""
    chunks = chunk_documents(load_documents(documents_dir))
    vectors = embed([c.text for c in chunks], "passage", model_name)

    storage_dir.mkdir(parents=True, exist_ok=True)
    meta = {"embedding_model": model_name, "count": len(chunks), "chunks": [asdict(c) for c in chunks]}

    # Write to temp files, then rename. A crash mid-build never leaves a half-written file under
    # the real name, and the stored count lets the loader reject a vectors/chunks pair that don't match.
    tmp_vectors, tmp_chunks = storage_dir / "vectors.tmp.npy", storage_dir / "chunks.tmp.json"
    np.save(tmp_vectors, vectors)
    tmp_chunks.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp_vectors, storage_dir / VECTORS)
    os.replace(tmp_chunks, storage_dir / CHUNKS)
    return len(chunks)
