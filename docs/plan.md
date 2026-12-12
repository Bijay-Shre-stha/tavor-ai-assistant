# Implementation Plan — Tavor AI

The design is in `docs/architecture.md` and the brief is in `Guide.md`. **Deadline: Tue 15 Dec 2026, 11:59 PM Nepal time.** The brief estimates 6–8 hours of work.

## Ground rules (ponytail)

- **Reuse the existing stub files** in `app/`, `scripts/` and `tests/`. Add a new file only when there is no stub for it.
- Keep dependencies minimal: `fastapi`, `uvicorn`, `pydantic-settings`, `sentence-transformers` (with CPU-only torch), `numpy`, `httpx`; `pytest` for tests only. No LangChain, no FAISS, no Ollama SDK.
- Each phase ends with **one runnable check**, then a commit to `main`. **Push only after the user says yes**: ask "push or not?" each time. This is a solo take-home and the graders read `main`'s history, so incremental commits on `main` are the point.
- `documents/`, `Guide.md` and `questions.json` are read-only (enforced by a hook). If something seems to need a change to them, the code is wrong.
- Mark a deliberate shortcut with a `# ponytail:` comment that names its limit.
- Ollama runs in Docker, even during development: `docker compose up -d ollama` exposes `localhost:11434`, so no local install is needed.

## Progress

- [x] **Phase 0 — Groundwork** (docs, plan, tooling, documents committed)
- [x] **Phase 1 — Skeleton**
- [x] **Phase 2 — Ingestion and chunking**
- [x] **Phase 3 — Embeddings and index**
- [x] **Phase 4 — Retrieval tests (decides the cross-language fallback)**: per-language top-4 search with e5-small
- [x] **Phase 5 — Answer service (Ollama)**: qwen3:4b, answer-first JSON, language and grounding checks; evidence check (second LLM call); rag-check 18/18 after run 9 (docs/results.md)
- [x] **Phase 6 — API tests**: contract fields, ≤5 sources, 422, abstention, floor skips LLM, 503, Hebrew; fake LLM, no Ollama needed
- [x] **Phase 7 — Calibrate and evaluate**: model chosen (qwen3:4b over 1.7b, by rag-check); `SIMILARITY_THRESHOLD=0.78` calibrated (docs/results.md), rag-check 18/18
- [x] **Phase 8 — Docker (stretch item)**: built, with the model cached in its own layer and HF offline. Still to do: the fresh-clone check
- [ ] **Phase 9 — README and submission**

---

## Phase 0 — Groundwork

- Commit the architecture doc, `CLAUDE.md`, this plan, the `Makefile`, the `.claude/` tooling (the `rag-check` and `zero` skills, the data-protection hook) and `documents/`.
- In `.gitignore`, ignore everything in `storage/` except `.gitkeep`.
- Remove the `evaluation/evaluate.py` stub, because Docker is the one stretch item.

**Done when:** pushed, and `git status` is clean apart from local-only files.

## Phase 1 — Skeleton (~45 min)

| File | Content |
|---|---|
| `requirements.txt` | The dependencies above, with pinned major versions. Torch is installed separately from the CPU index (`make install`). |
| `app/core/config.py` | `Settings(BaseSettings)` reading `.env`: the Ollama host, model and timeout; the embedding model; the documents and storage directories; `TOP_K_PER_LANGUAGE`; `SIMILARITY_THRESHOLD`. |
| `app/schemas/ask.py` | `AskRequest(question: str)`, rejecting blank questions (422); `Source(document, passage)`; `AskResponse(answer, answerable, sources ≤5)`. |
| `app/main.py` + `app/api/routes.py` | The FastAPI app and `POST /ask` wired to the service. For now the route returns 503 "not implemented". |

**Check:** `make run`, then a blank question returns 422.
**Commit:** `Add FastAPI skeleton, settings and /ask schemas`

## Phase 2 — Ingestion and chunking (~1 h)

- `loader.py`: read `*.md` as UTF-8, record the language from the filename prefix, and fail clearly on a missing or empty folder or file.
- `chunker.py`: one chunk per `##`/`###` section. Prefix each chunk with `Title > Section > Subsection`, keep tables whole, use no overlap, and split at paragraphs only above about 250 words.
- Print the chunks for every document and read them, the Hebrew ones included.

**Check:** `tests/test_retrieval.py::test_chunks`: every table chunk keeps its header row, and every chunk's body text is found verbatim in its document.
**Commit:** `Add document loader and section-based chunker`

## Phase 3 — Embeddings and index (~45 min)

- `embeddings.py`: load `EMBEDDING_MODEL` once, with `encode(texts, kind="query"|"passage")` adding the E5 prefix, normalized.
- `indexer.py` + `scripts/build_index.py`: write `vectors.npy` and `chunks.json` (with `embedding_model` and `count`) to a temporary path, then rename them into `storage/`.
- `vector_store.py`: load the index, check the row count and the model name, and provide `search(q, k)` → `[(chunk, score)]` using `vectors @ q`.

**Check:** `make index` runs; a short script prints the top 3 for one English and one Hebrew question.
**Commit:** `Build and persist multilingual E5 index with numpy search`

## Phase 4 — Retrieval tests (~30 min), **the key decision point**

`tests/test_retrieval.py`:
- An English question → the right English document ranked first.
- A Hebrew question → the right Hebrew document ranked first.
- **q5 (an English question whose answer is only in Hebrew) → `he_03_repair_lab.md` in the top 5.**

If q5 fails, switch `EMBEDDING_MODEL` to `multilingual-e5-base` and rebuild. Add the translated second query (architecture §8) only if that also fails. Record the outcome; it's material for your decision log.

**Check:** `make test` passes.
**Commit:** `Add retrieval tests for English, Hebrew and cross-language`

## Phase 5 — Answer service (~1.5 h)

- `prompts.py`: grounded-answer rules, the target language filled in by code, and treating passages as data.
- `qa_service.py`:
  1. Detect the question's language from Hebrew vs Latin character counts.
  2. Search the top-k.
  3. **Off-topic floor:** if the top score is below `SIMILARITY_THRESHOLD`, abstain without calling the LLM.
  4. Call Ollama with one `httpx.post` to `/api/chat`, with `format` = the JSON schema, `temperature: 0`, and `stream: false`.
  5. Validate the reply with Pydantic: `{answer, used, answerable}`, in that order, so the model judges `answerable` after it has written the answer. An answer that cites no passage abstains, and a wrong-language answer is a 503.
  6. **Number grounding check:** if a number in the answer appears in none of the passages it used, abstain. This guards against small-model guesses.
  7. Sources = the `used` chunks in retrieval order, at most 5. Drop invented ids.
  8. Abstain with a fixed message in the question's language and `sources: []`.
  9. Ollama down, a timeout or invalid JSON → 503.

**Check:** `docker compose up -d ollama`, pull the model, `make run`, then `make check` (rag-check).
**Commit:** `Add grounded answer service with Ollama, abstention and 503 handling`

## Phase 6 — API tests (~30 min)

`tests/test_api.py`, with the LLM call replaced by a fake via `monkeypatch`:
- Exact fields and types.
- At most 5 sources.
- A blank question returns 422.
- An abstention returns `sources: []`.
- A score below the floor never calls the LLM.
- An LLM error returns 503.
- A Hebrew question gets a Hebrew answer.

**Check:** `make test` passes without Ollama running.
**Commit:** `Add API contract tests with fake LLM`

## Phase 7 — Calibrate and evaluate (~45 min)

- Record the top scores for answerable and off-topic questions, set `SIMILARITY_THRESHOLD` just below the lowest answerable score, and write it in `.env.example`.
- ~~Compare models~~ Done: `qwen3:1.7b` scored 12/18 and `qwen3:4b` 15/18 (17/18 now), so `qwen3:4b` is the default (docs/results.md).
- Fix root causes in general code; never special-case the wording of a sample question.

**Check:** `make check`: all 6 samples correct, and the probes reviewed.
**Commit:** `Calibrate similarity floor and choose Ollama model`

## Phase 8 — Docker (~1 h), the stretch item

- `Dockerfile`: `python:3.11-slim`, CPU torch first, then the requirements, `COPY` the app, scripts and documents, `RUN build_index.py`, `CMD uvicorn`.
- `docker-compose.yml`: `ollama` (volume, healthcheck, port 11434), the one-shot `ollama-pull`, and `api` (waits for the pull to finish; port 8000).
- `.dockerignore`: `.env`, `.git`, `.venv`, `storage/`, `dev/`, `.claude/`.

**Check:** a fresh clone into an empty folder, `docker compose up --build`, then `make check` passes against the container.
**Commit:** `Add Docker setup: api + ollama with automatic model pull`

## Phase 9 — README and submission (~1 h)

- Setup in five commands or fewer, Docker first, with the plain commands shown before `make`.
- Design: the models, NumPy search, chunking, the threshold with its numbers, and the Ollama model with its latency.
- Results table from a real `rag-check` run. Limitations. Time spent.
- **Decision log: written by you.** Claude can list facts to draw on, but doesn't write it.
- Final pass: `ponytail:ponytail-review` over the repo, a secrets check, the repo set to public, and reply to the task email with the link before the deadline.

**Commit:** `Add README` (the decision log in its own commit, by you).
