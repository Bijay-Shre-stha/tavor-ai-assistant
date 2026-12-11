---
name: rag-check
description: Run the Tavor AI /ask service against questions.json plus held-out English, Hebrew, cross-language and unanswerable probe questions, then report per question whether the answer, answerable flag, source document, answer language and response schema are right. Use this whenever the user changes chunking, embeddings, the similarity threshold, the prompt, or qa_service, or asks "does it still work", "run the questions", "check retrieval", "test Hebrew", "why is q5 wrong", or wants the Results table for the README — even if they don't say "rag-check".
---

# rag-check

Ask the running service real questions and show exactly where it goes wrong. Graders use the same `/ask` contract and also ask hidden questions, so a regression found here is points saved.

## Steps

1. **Index is current.** If anything under `app/ingestion/`, `app/retrieval/`, `EMBEDDING_MODEL` or `documents/` changed since `storage/` was written, run `python scripts/build_index.py` first. Stale indexes give confusing source-citation errors.
2. **Service is up.** Check `curl -s -X POST localhost:8000/ask -H "Content-Type: application/json" -d '{"question":"hi"}'`. If it isn't running, start `uvicorn app.main:app` in the background and wait until it answers. The first start downloads the embedding model, which is slow.
3. **Run the check:**
   ```bash
   python .claude/skills/rag-check/check.py            # all 6 + 12 probes
   python .claude/skills/rag-check/check.py --id q5    # one question
   python .claude/skills/rag-check/check.py --only questions
   ```
   It is stdlib-only and exits 1 on any hard failure. `--selftest` checks the grader itself.
4. **Grade `questions.json` answers by reading.** The script checks schema, `answerable`, source doc, and language for all cases, but only the probes have machine-checked key facts. For q1–q6, compare `answer` to the printed `expect` line yourself and say plainly whether each is correct.
5. **Diagnose before fixing.** For each failure, name the layer:
   - wrong/missing source doc → retrieval (chunking, E5 `query:`/`passage:` prefixes, top-k). Print the top retrieved chunks with scores to see it.
   - right doc but wrong `answerable` → the threshold gate (compare the top score with `SIMILARITY_THRESHOLD`).
   - right doc, wrong fact or language → the prompt or LLM.
   - `request failed` → a server error; read the uvicorn log.

## Report

Lead with the score line, then show one row per failing or warned case: id, question (English gloss for Hebrew), what was wrong, and the likely layer. Skip passing rows unless the user asked for the full table.

When the user wants the README **Results** table, produce one for the 6 `questions.json` items only:

| # | Question | System answer | Correct? |

Use the real answers from this run. Never write "correct" for a row you didn't verify.

## Don't overfit

A probe failure that passing q1–q6 hides is the important signal. Fix the general cause, such as chunk boundaries, a threshold calibrated on both sets, or prompt wording. Don't fix it with special cases for a question's wording, and don't edit `probes.json` to make a failing probe pass. If a probe's expectation is genuinely wrong, check it against `documents/` and say so.
