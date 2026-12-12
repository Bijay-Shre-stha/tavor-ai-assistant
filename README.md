# Tavor AI: Ask the Documents

A FastAPI service that answers customer questions in English or Hebrew. It uses only the 12 Tavor Trail
Gear help-centre documents in `documents/`. When the documents don't contain the answer, it says so
instead of guessing. Everything runs locally on a CPU: there are no API keys and no paid services.

```
POST /ask  {"question": "..."}
  -> {"answer": "...", "answerable": true|false, "sources": [{"document": "...", "passage": "..."}]}
```

## Setup and run

**With Docker (recommended).** Docker Desktop needs **at least 6 GB of memory** (Settings → Resources);
the local LLM is killed while loading with less.

```bash
git clone https://github.com/Bijay-Shre-stha/tavor-ai-assistant.git
cd tavor-ai-assistant
docker compose up --build        # or: make up
```

The first start downloads the LLM (`qwen3:4b`, ~2.5 GB) once. The API is ready when the log shows
`Uvicorn running on http://0.0.0.0:8000`. Then, from a second terminal:

```bash
curl -X POST http://localhost:8000/ask -H "Content-Type: application/json" -d '{"question": "How much does standard delivery cost?"}'
```

On Windows PowerShell, use this instead (its `curl` is a different command and mangles the JSON quotes):

```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:8000/ask -ContentType "application/json" -Body '{"question": "How much does standard delivery cost?"}'
```

Or try questions from the browser on any OS, at http://localhost:8000/docs (**POST /ask** → *Try it out*).
An answer takes about 30 to 60 seconds on a CPU (see Results).

**Without Docker.** You need Python 3.10+ and [Ollama](https://ollama.com) running:

```bash
pip install torch --index-url https://download.pytorch.org/whl/cpu   # make install (both pip lines)
pip install -r requirements.txt
ollama pull qwen3:4b                  # make model
python scripts/build_index.py         # make index
uvicorn app.main:app                  # make run
```

Settings are read from environment variables or `.env`; `.env.example` lists them with their defaults.
The `make` targets are optional one-line shortcuts for the same commands. `make help` lists them all,
including `make test` (`pip install pytest`, then `pytest`), `make check` (the evaluation below against the running API) and
`make down` (stop the Docker stack).

## Design

```
build time:  documents/*.md -> loader -> chunker (one chunk per heading section) -> e5 embeddings -> storage/
question:    detect language -> embed -> top 4 EN + top 4 HE chunks -> similarity floor
             -> LLM answers in JSON with citations -> checks in code -> LLM evidence check -> response
```

- **Embeddings: `intfloat/multilingual-e5-small`** (sentence-transformers, CPU). It is multilingual, so
  an English question can find a Hebrew passage and the other way round. It is small enough to run fast
  on a laptop. I measured `multilingual-e5-base`: retrieval was no better and queries took twice as long.
- **Vector store: none, just NumPy.** There are 100 chunks. A normalised dot product over a 100×384
  matrix is exact and takes microseconds, so FAISS or a vector database would add a dependency for no
  gain. The index (`vectors.npy` + `chunks.json`) is built once by `scripts/build_index.py` (in Docker,
  at image build time). The API refuses to start if the index is missing or was built with a different
  embedding model.
- **Chunking: one chunk per Markdown heading section**, prefixed with the document title and heading
  path. Tables stay whole and there is no overlap. The documents are short and each section covers one
  topic (a branch, a fee, a policy), so fixed-size windows would mix topics into one chunk.
- **Search: per language, then merged.** One global ranking favoured passages in the question's own
  language: an English question whose answer exists only in Hebrew (q5, zipper repair) lost to loosely
  related English chunks. Taking the top 4 from each language and merging by score found every answer
  fact in testing.
- **LLM: Ollama with `qwen3:4b`**, `temperature 0`, thinking off. It is free, local and multilingual.
  The reply is forced to JSON with the fields in the order `answer`, `used` (the passages it cites),
  `answerable`, so the model writes and grounds its answer before judging it. `qwen3:1.7b` scored 12/18
  on my test set against 15/18 for `4b` (before the later fixes). The model is set by `OLLAMA_MODEL`.
- **Abstaining instead of guessing** is layered, cheapest first:
  1. **Similarity floor** (`SIMILARITY_THRESHOLD=0.78`): if the best chunk scores below it, the service
     abstains without calling the LLM. I calibrated it with `scripts/calibrate_threshold.py`. The lowest
     answerable score was 0.806 (37 questions), but off-topic questions scored 0.731–0.815 ("hello" scored
     0.815). The ranges overlap, so the floor can only be a cheap, permissive filter: 0.78 blocks no
     answerable question and half of the off-topic ones.
  2. **The LLM's own judgement** (`answerable` in its JSON).
  3. **Checks in code:** an answer that cites no passage abstains; an answer containing a number that
     isn't in the cited passages abstains; an answer in the wrong language is an error.
  4. **Evidence check:** a second short LLM call sees only the question and the cited passages. It writes
     what the question asks, then what the passage is about, then whether they match. This catches
     near-misses such as "how much does it cost to *buy* a sleeping bag?" answered with the *rental*
     price.
- **Failures are explicit.** If Ollama is down, the model isn't pulled, the call times out or the reply
  isn't valid JSON, `/ask` returns HTTP 503 with the reason. It never falls back to an invented answer.

More detail: `docs/architecture.md` (design), `docs/results.md` (every evaluation run and what each
failure taught).

## Results

The 6 questions in `questions.json`, answered by the running service (`qwen3:4b` on a CPU-only
laptop, `SIMILARITY_THRESHOLD=0.78`). Answers are copied from the actual responses.

| # | Question | Answer | Sources | Correct |
|---|----------|--------|---------|---------|
| q1 | How much does standard delivery cost, and from what order value is it free? | Standard delivery costs 25 NIS and is free for orders above 349 NIS. | `en_02_shipping_policy.md` | ✅ |
| q2 | I am a Summit Club member. How many days do I have to return an item? | 30 days | `en_03_returns_and_refunds.md` | ✅ |
| q3 | מה שעות הפתיחה של הסניף בבאר שבע ביום שלישי? | 9:30 עד 19:00 | `he_01_branches_and_pickup.md` | ✅ |
| q4 | כמה עולה להשכיר אוהל זוגי ליום, ומה תקופת ההשכרה המינימלית? | השכרת אוהל זוגי ליום עולה 60 ₪ ותקופת ההשכרה המינימלית היא 2 ימים | `he_04_gear_rental.md` | ✅ |
| q5 | How much does it cost to replace a zipper at the repair lab? | The cost to replace a zipper at the repair lab is 90 ₪ | `he_03_repair_lab.md` | ✅ |
| q6 | What is the purchase price of the Ridgeline Aravah 2 tent? | The documents don't contain this information. (`answerable: false`) | — | ✅ |

**6/6 correct.** I also test 12 held-out questions I wrote (English, Hebrew, both directions across
languages, and unanswerable ones) with `python .claude/skills/rag-check/check.py`: all 18 pass. The
score went from 0/18 to 18/18 over ten runs, logged in `docs/results.md`.

Latency on my laptop (8 cores, CPU only, Docker with the default limits: no CPU cap, 4 GB for Ollama),
timed over all 18 rag-check questions: **31–55 s per question, 41 s on average**, because an answered
question needs two LLM calls. A question below the similarity floor returns in about 1 s. Capping Ollama
at 4 CPUs (`OLLAMA_CPUS=4`) made the same run average 59 s (45–74 s). The model is loaded when the API
starts and stays in memory, so the first question doesn't wait for it. Ollama handles one request at a
time, so parallel requests queue.

## Decision log

### Decisions

1. **A second LLM call that checks the evidence.** p11 asks how much it costs to *buy* a sleeping bag.
   The documents only list a *rental* price, and the model kept answering with it. Three simpler fixes
   didn't change that. So once an answer passes the checks in code, a short second call writes down what
   the question asks and what the passage is about, then judges whether they match. Making the model state
   both sides before it judges is what caught p11. It costs one more call per answered question;
   questions the service abstains on skip it.
2. **A similarity threshold that only filters, measured instead of guessed.** I hoped the retrieval score
   could separate answerable from off-topic questions, so I measured it on 37 answerable and 16 off-topic
   questions. The ranges overlap: "hello" scored 0.815, my lowest answerable question 0.806. So the
   threshold (0.78) only skips the LLM for obvious off-topic questions, and the LLM decides the rest. I set
   it below every answerable score, because missing a real answer is worse than spending one LLM call.
3. **`qwen3:4b` instead of `qwen3:1.7b`, chosen by test score.** The 1.7b model scored 12/18 on my test
   set: it refused when an English question's answer was in a Hebrew document (q5, p5) and answered
   questions it should have declined (p10, p11). The 4b model scored 15/18 with no other change. It costs
   a 2.5 GB download, 6 GB of Docker memory and slower answers; I chose correct answers over fast ones.

### What didn't work

**Translating wrong-language answers.** Some Hebrew questions came back "answered in English", so I asked
the model to translate those answers. The translations were wrong: "replacing a backpack buckle costs 35
NIS" came back as Hebrew for something like "preparing a window for storage: 35 NIS". A wrong translation
is invented content, so I removed it. Then I found the real cause: most of those answers were bare figures
like `30 ₪`, which my language check counted as English. Fixing the check fixed the failures.

## Limitations

- **Slow on CPU.** An answered question needs two LLM calls. A GPU, or a smaller model once it scores as
  well, would cut this.
- **Abstention depends on a 4B model's judgement.** The checks in code catch invented numbers and
  uncited answers, but whether an on-topic passage really answers the question is the LLM's call. During
  development, borderline cross-language questions flipped between runs when the prompt changed.
- **The test set is small**: 18 questions, 6 of them mine to tune on. With more time I'd write a larger
  held-out set (especially Hebrew questions and near-misses) and measure precision of abstention.
- **The number check is strict.** A correct conversion ("1 PM" for "13:00") or sum (25 + 60) abstains,
  because the number isn't written in the passage. That trades some correct answers for never inventing
  a price.
- **Language detection is English vs Hebrew only**, by counting Hebrew and Latin words. A question in
  another language is treated as English.
- **The index is rebuilt by hand.** Changing a document means running `scripts/build_index.py` again
  (or rebuilding the image).
- **Retrieval is dense only.** Hybrid search (BM25 for exact terms such as product names) or a
  cross-encoder reranker would help with a larger document set; with 100 chunks it wasn't needed.
- **Single-turn**: no conversation history, no streaming.

## Time spent

About **11 hours** of work, spread over 36 hours (11 Dec 01:09 to 12 Dec 13:10, Nepal time):

| When | Hours | Work |
|------|-------|------|
| 11 Dec, night | ~1 | Reading the brief, repo setup |
| 11 Dec 19:30 – 12 Dec 02:30 | ~6.5 | Architecture and plan, ingestion, index, retrieval, answer service, Docker, rag-check runs 1–9 |
| 12 Dec 09:30 – 13:10 | ~3.5 | API tests, threshold calibration, Docker resource limits, README |

Estimated from the git history.
