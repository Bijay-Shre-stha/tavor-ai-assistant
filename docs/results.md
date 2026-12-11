# Evaluation results — rag-check log

Every number here comes from a real `rag-check` run (`.claude/skills/rag-check/check.py`): the 6 questions
in `questions.json` (q1–q6) plus 12 held-out probes (p1–p12: English, Hebrew, cross-language and
unanswerable). Stack: Docker on a CPU-only laptop, `intfloat/multilingual-e5-small`, top-4 per language.

## Runs (2026-12-11)

| # | LLM | Change | Score | Time / question |
|---|-----|--------|-------|-----------------|
| 1 | qwen3:1.7b | first run | 0/18 | — (every request 503) |
| 2 | qwen3:1.7b | Docker memory 1.9 → 6 GB | 12/18 | ~20 s (not timed) |
| 3 | qwen3:4b | bigger model | 15/18 | ~33 s |
| 4 | qwen3:4b | translate wrong-language answers (rejected) | 15/18 | ~39 s |
| 5 | qwen3:4b | language check treats bare figures as neutral | **16/18** ¹ | ~33 s |

¹ Run 5 reported 14/18: p6, p7 and p8 failed with a timeout and dropped connections while Docker itself
stopped responding. Rerun one at a time, p7 and p8 pass and p6 fails as before (an abstention, below).

## Failures and what they taught

### Run 1: every request 503 — infrastructure
Ollama's `llama-server` was killed (`signal: killed`) while loading the model: the Docker VM had 1.9 GiB
of RAM. The service did the right thing (a clear 503, no invented answer). Fix: Docker Desktop memory 6 GB.
With qwen3:4b, Ollama uses ~4.6 GB, so **graders need at least 6 GB of Docker memory** (README).

### Run 2 (qwen3:1.7b): 6 failures — model judgement, not retrieval
Retrieval had already found every answer fact (Phase 4 tests). The model:
- abstained on answerable cross-language questions (q5 zipper repair, p5 rental deposit: English
  question, answer only in a Hebrew doc) and on p2 (Peak tier, English doc);
- answered near-miss questions it should have declined (p10 tent colours, p11 buying a sleeping bag);
- cited the Summit Club doc but not the returns doc for q2.

### Run 3 (qwen3:4b): 3 failures
The bigger model fixed all cross-language misses except p6 and declined p10 correctly. Remaining:
p6 (wrong abstention), p8 and p11 reported as "answered in English" for Hebrew questions.

### Run 4: translation fallback — rejected
Idea: detect a wrong-language answer and ask the model to translate it. Two problems:
1. Without a JSON schema, Qwen3 writes its reasoning as plain text even with `think: false` and ran
   into the 120 s timeout. With a schema it took 5 s.
2. **The translations were wrong.** "Replacing a backpack buckle costs 35 NIS" came back as Hebrew for
   roughly "preparing a window for storage, window check: 35 NIS". A mistranslated answer is invented
   content, which the brief forbids. Removed.

### Root cause of the "Hebrew answered in English" failures — the checker, not the model
The model's real answer to p8 was `30 ₪`: correct, and in no language at all. Both language detectors
(`detect_language` in the service and `lang_of` in rag-check) count words, found 0 Hebrew vs 0 Latin,
and defaulted to English. Fix: an answer with no words fits either language; an answer with words in
the wrong language is a 503 (a model failure, not "not in the documents"). Tests:
`tests/test_qa_service.py`.

## Open failures (run 5)

| Q | Question | Expected | Got | Cause |
|---|----------|----------|-----|-------|
| p6 | If I spend 1,500 NIS, how many interest-free installments can I pay in? | 6, from `he_02_payments.md` | "not found" | Model misses the fact in a Hebrew passage for an English question |
| p11 | כמה עולה לקנות שק שינה? (How much does it cost to buy a sleeping bag?) | not answerable | `30 ₪`, 1 source | Model answers a near-miss, probably with the rental price |

Both are the model's answerable/not-answerable judgement. Next experiment: put `answerable` last in the
JSON schema so the model writes the answer and its citations before deciding.
