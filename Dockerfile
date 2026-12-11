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
COPY app ./app
COPY scripts ./scripts
COPY documents ./documents
RUN python scripts/build_index.py

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
