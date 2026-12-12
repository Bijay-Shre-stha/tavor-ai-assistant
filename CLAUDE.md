# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A take-home task, "Ask the Documents", for Matat. Its deadline is **15 Dec 2026, 11:59 PM Nepal time**. Build a FastAPI RAG service that answers customer questions in English or Hebrew, using only the 12 Markdown help-centre docs in `documents/` (6 `en_*`, 6 `he_*`; the Hebrew docs are **not** translations of the English ones). The full brief is in `Guide.md` and the design is in `docs/architecture.md`. Read both before making non-trivial changes. `Guide.md` and `questions.json` are gitignored. `documents/` is committed, because the Docker build needs it.

**Current state:** Phases 0–6 done, and Docker (Phase 8) is built: `/ask` answers with Ollama `qwen3:4b`. rag-check scores **18/18** (run 10, with the similarity floor on). Every rag-check run, and what each failure taught, is logged in `docs/results.md`; add a row for each new run. Phase 7 is done: `SIMILARITY_THRESHOLD=0.78`, from `scripts/calibrate_threshold.py`. Next: Phase 9 (README). Progress is tracked in `docs/plan.md`. Local venv: `.venv` (CPU torch). There are 27 tests: `.venv/Scripts/python -m pytest`.

## Commands

```bash
pip install torch --index-url https://download.pytorch.org/whl/cpu   # CPU-only torch first
pip install -r requirements.txt
ollama pull qwen3:4b                    # local LLM (non-Docker path)
python scripts/build_index.py          # writes storage/vectors.npy + storage/chunks.json
python scripts/calibrate_threshold.py  # top retrieval scores -> SIMILARITY_THRESHOLD (no Ollama)
uvicorn app.main:app --reload
pytest                                 # all tests
pytest tests/test_retrieval.py::test_name   # single test
python .claude/skills/rag-check/check.py    # end-to-end check against the running service

docker compose up --build              # full stack: ollama + model pull + api on :8000
```

The `Makefile` wraps each of these (`make help` lists them: install, model, index, calibrate, run, test, check, up, down, logs). Keep every target a one-line alias for a plain command, with no shell-specific syntax (it runs under Windows `cmd` and `sh`). The README must not require `make`.

## API contract (fixed: graders test it with a script)

`POST /ask` `{"question": str}` returns `{"answer": str, "answerable": bool, "sources": [{"document": filename, "passage": chunk_text}]}`.
- Do not rename or add top-level fields.
- `sources` holds at most 5 entries, best first.
- `answer` must be in the same language as the question.
- When the docs lack the answer, return `answerable: false` with an honest not-found answer, without guessing. Sources should then be empty.

## Architecture

There are two separate workflows. The API never re-embeds the documents on startup.
1. **Index build** (`scripts/build_index.py` → `app/ingestion/`): `loader` reads the docs as UTF-8 and tags language from the filename prefix. `chunker` makes one chunk per heading section, prefixed with the document title and heading path. Tables stay whole and there is no overlap; the documents are tiny, so fixed-size chunks would merge topics. `indexer` writes `vectors.npy` and `chunks.json` (which records the embedding model name) atomically to `storage/`. The service refuses to start on a row-count or model mismatch.
2. **Answer** (`app/api/routes.py` → `app/services/qa_service.py`): the service detects the question's language in code and searches **one shared EN+HE index, taking the top `TOP_K_PER_LANGUAGE` (4) chunks from each language** and merging by score. A single global ranking is language-biased: English questions with Hebrew-only answers (q5) lost to loosely related English chunks (0/4 cross-language with e5-small). Per-language search fixed it (14/14 answer facts found). If the top score is below `SIMILARITY_THRESHOLD` (a permissive off-topic floor), it abstains **without calling the LLM**. Otherwise the local Ollama model returns JSON `{answer, used, answerable}` (the schema is passed as Ollama's `format`). The field order is deliberate: the model writes the answer and its citations before it judges `answerable`. That reply decides `answerable` and which chunks go in `sources`. The code then checks the reply (`qa_service.py`): an answer that cites no passage abstains, a number not found in the cited passages abstains (`numbers_are_grounded`), and an answer in the wrong language is a 503. Last, `verify_evidence` makes a second short Ollama call that writes `question_asks`, then `passage_is_about`, then `supported`; if the two don't match (p11: buying vs a rental price), the service abstains. Only answers that passed every check in code pay for this call. The prompt rules live in `app/core/prompts.py`; test any prompt change with a full rag-check, because changes move failures around (see `docs/results.md`). E5 scores are compressed (~0.7–0.9), so similarity alone can't catch near-miss questions like q6. Ollama down, the model not pulled, a timeout or invalid JSON give HTTP 503, never a fake answer. See `docs/architecture.md` §8–9 and §13.

Key technical choices:
- Embeddings: `intfloat/multilingual-e5-small` on CPU (`-base` was measured and gave no gain over per-language search, at 2× query time). E5 **requires** the `query: ` / `passage: ` prefixes. Use normalized vectors and an exact NumPy dot product; FAISS is not used because there are only ~100 chunks.
- LLM: **Ollama** (local, no API key), called with one `httpx` POST to `{OLLAMA_HOST}/api/chat` with `temperature: 0`. The model comes from `OLLAMA_MODEL` (default `qwen3:4b`, ~2.5 GB, needs ~6 GB Docker memory; `think: false`; pick by `rag-check` score and latency); never hardcode it. In Docker, `OLLAMA_HOST=http://ollama:11434` (the service name), and the one-shot `ollama-pull` service must finish before `api` starts.
- Config comes from env vars and `.env` (see `.env.example`). `SIMILARITY_THRESHOLD` must be calibrated by testing and documented, not left as a guess.
- Fail clearly when the index is missing or Ollama isn't reachable; never return a fabricated answer when the LLM call fails.

## Protected reference data (never modify)

`documents/**`, `Guide.md` and `questions.json` are the task's fixed inputs. Read them, but never edit, move, rename, reformat or delete them. They are enforced read-only by deny rules plus a `PreToolUse` hook (`.claude/settings.json`, `.claude/hooks/protect_data.py`) and the Windows read-only attribute. If a test or a fix seems to need a change to them, the code is wrong, not the data.

## Constraints

- Python 3.10+, free models and APIs only, runs on a CPU-only laptop.
- Don't add a large RAG framework (e.g. LangChain) without a concrete need.
- The stretch item is **Docker** (`docs/architecture.md` §5.1), and it is built. The image installs the CPU-only PyTorch wheel first, downloads the embedding model in its own cached layer, then sets `HF_HUB_OFFLINE=1` and builds the index at image build time. No Hugging Face token is needed, because the model is public.
- Graders also ask hidden questions, so don't tune for the 6 in `questions.json`.
- The README needs these sections: Setup and run (≤5 commands), Design, Results table, Decision log, Limitations, Time spent. The decision log must be written by the user personally, so don't write it for them.
- Commit incrementally; graders read the git history.
