# Tavor AI API image: FastAPI + local E5 embeddings + a prebuilt index. The LLM runs in the
# separate `ollama` service (see docker-compose.yml).
FROM python:3.11-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/app/.hf

# CPU-only torch first: otherwise sentence-transformers pulls the CUDA build (2-3 GB more).
COPY requirements.txt .
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu \
 && pip install -r requirements.txt

# The index is built at image build time, so the container starts fast and offline.
# Changing the documents or EMBEDDING_MODEL means rebuilding the image.
ARG EMBEDDING_MODEL=intfloat/multilingual-e5-small
ENV EMBEDDING_MODEL=${EMBEDDING_MODEL}
# Download the embedding model in its own layer, before the code is copied: a code change then
# reuses the cached model instead of downloading it from Hugging Face on every rebuild.
RUN python -c "import os; from sentence_transformers import SentenceTransformer; SentenceTransformer(os.environ['EMBEDDING_MODEL'])"
# From here on the model is local: the index build and the running API never call Hugging Face.
ENV HF_HUB_OFFLINE=1
COPY app ./app
COPY scripts ./scripts
COPY documents ./documents
RUN python scripts/build_index.py

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
