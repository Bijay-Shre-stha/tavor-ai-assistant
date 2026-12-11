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
| 5 | qwen3:4b | language check treats bare figures as neutral | 16/18 ¹ | ~33 s |
| 6 | qwen3:4b | JSON order answer→used→answerable; uncited answer abstains; full sentences | **16/18** | ~41 s |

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

### Run 6: answer before judging
Changes: the JSON schema now orders the fields `answer, used, answerable`, so the model writes the answer
and its citations before it judges answerability. An answer that cites no passage now abstains (the code
used to cite passage 1 on the model's behalf). The prompt asks for complete sentences, to read passages
in any language, and says a passage about something related but different does not answer.

Effect: **p6 fixed** (English question, answer in a Hebrew doc: "You can pay in up to 6 interest-free
installments"). English answers became full sentences ("Standard delivery costs 25 NIS and is free for
orders above 349 NIS."). Hebrew answers stay terse (`30 ₪`, `רחוב הנמל 48`). **p9 regressed**: a Hebrew
question whose answer is in an English doc now abstains. Same score, different miss: the remaining
cross-language failures move between runs, so they are model noise around the decision, not one bug.

## Open failures (run 6)

| Q | Question | Expected | Got | Cause |
|---|----------|----------|-----|-------|
| p9 | תוך כמה ימים אפשר להחזיר מוצר ולקבל החזר כספי? (Within how many days can I return a product for a refund?) | 14, from `en_03_returns_and_refunds.md` | "not found" | Model misses the fact in an English passage for a Hebrew question |
| p11 | כמה עולה לקנות שק שינה? (How much does it cost to buy a sleeping bag?) | not answerable | `30 ₪` | `he_04_gear_rental.md` lists a sleeping bag at 30 ₪ — the **daily rental** price. The model answers a purchase question with it |

Both are the 4B model's judgement on near-identical wording (rent vs buy) or across languages. A bigger
model would likely fix them but does not fit the CPU/RAM budget; this is a documented limitation.
