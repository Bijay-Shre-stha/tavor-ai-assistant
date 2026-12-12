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
An answer takes one to two minutes on a CPU (see Results).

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

Latency on my laptop (CPU only, Docker with the default limits: Ollama gets 4 CPUs and 4 GB): **61–129 s
per answered question** (q1–q5, about 100 s on average), because an answer needs two LLM calls. A
question the documents can't answer stops after one call: q6 took 19 s. Ollama handles one request at a
time, so parallel requests queue. For faster answers, raise `OLLAMA_CPUS` in `.env` (`OLLAMA_TIMEOUT`,
300 s per LLM call by default, covers the capped speed); without the CPU cap, earlier runs took about 33–49 s per question.

## Decision log

### Decisions

1. **`qwen3:4b` instead of `qwen3:1.7b`.** I started with `qwen3:1.7b` because it is small and fast. It
   scored 12/18 on my test set. It refused to answer when the question was in English and the answer was
   in a Hebrew document (q5, p5), and it answered questions it should have declined (p10, p11). `qwen3:4b`
   scored 15/18 with no other change. The price is a 2.5 GB download, at least 6 GB of Docker memory, and
   slower answers. I chose correctness over speed.
2. **NumPy instead of a vector database.** There are only 100 chunks. An exact dot product over them takes
   microseconds, so FAISS or a vector database would have added a dependency and gained nothing. If the
   document set grew to many thousands of chunks, I would switch.
3. **A second LLM call to check the evidence.** p11 asks how much it costs to *buy* a sleeping bag. The
   documents only list a *rental* price, and the model kept answering with it. Three simpler fixes I tried didn't change
   that. So after an answer passes the checks in code, a short second call writes down what the question
   asks and what the passage is about, then judges whether they match. That caught p11. It costs one more
   call per answered question; questions the service abstains on skip it.
4. **A permissive similarity threshold (0.78).** I hoped the retrieval score could separate answerable
   from off-topic questions, but the ranges overlap: "hello" scored 0.815 and my lowest answerable question
   scored 0.806. So the threshold only filters out obvious off-topic questions, and the LLM decides the
   rest. I set it 0.025 below the lowest answerable score, because missing a real answer is worse than
   spending one LLM call.
5. **An error instead of a fake answer.** If Ollama is down, the model is missing, the call times out or
   the reply isn't valid JSON, `/ask` returns HTTP 503. I didn't return `answerable: false` in those cases,
   because "the LLM failed" is not the same as "the documents don't say".

### What didn't work

- **Translating wrong-language answers.** Sometimes the model answered a Hebrew question in English, so I
  asked it to translate the answer. The translations were wrong: "replacing a backpack buckle costs 35
  NIS" came back as Hebrew for something like "preparing a window for storage: 35 NIS". A wrong translation
  is invented content, so I removed it. It also turned out that most "wrong-language" answers were bare
  figures like `30 ₪`, which my language check mislabelled as English. I fixed the check instead.
- **Few-shot examples in the prompt.** I added two invented examples, one answer across languages and one
  "related but different" decline. The score stayed at 15/18, but the failures got worse: p9 answered the
  refund window confidently with a number from another document. A confident wrong answer is the worst
  outcome here, so I reverted it.
- **A bigger embedding model.** I tried `multilingual-e5-base` instead of `e5-small`. Once I searched each
  language separately, it found nothing that `e5-small` missed, and queries took twice as long. I kept
  `e5-small`.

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
