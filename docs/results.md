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
| 6 | qwen3:4b | JSON order answer→used→answerable; uncited answer abstains; full sentences | **15/18** ² | ~41 s |
| 7 | qwen3:4b | two invented few-shot examples (rejected) | 15/18 ² | ~49 s |
| 8 | qwen3:4b | prompt rule: copy figures exactly from the passage you cite | 17/18 | not timed |
| 9 | qwen3:4b | evidence check: second call compares what the question asks with what the passage is about | **18/18** | not timed |
| 10 | qwen3:4b | `SIMILARITY_THRESHOLD=0.78` (was 0.0, off); p12 now abstains at the floor, no LLM call | **18/18** | not timed |
| 11 | qwen3:4b | no CPU cap on Ollama (was 4 of 8 cores), model kept loaded; capped rerun for comparison: 18/18, mean 59 s | **18/18** | mean 41 s (31–55 s) |

¹ Run 5 reported 14/18: p6, p7 and p8 failed with a timeout and dropped connections while Docker itself
stopped responding. Rerun one at a time, p7 and p8 pass and p6 fails as before (an abstention, below).

² rag-check reported 16/18 for run 6, but it fact-checks only the probes (p1–p12). For q1–q6 it prints
the expected answer to be compared by reading. Doing that showed run 6 answered q3 (Beersheba hours on
Tuesday) `9:30 עד 14:00`, the Friday hours; the right answer is 9:30 to 19:00. Earlier runs may hide the
same kind of miss.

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

### Run 7: few-shot examples — rejected
Two invented examples were added to the prompt (binocular cleaning, a topic in no document): one
cross-language answer, one "related but different" decline. Result 15/18, no better than run 6, and the
failures got worse in kind: p9 confidently answered the refund window with the 7-day pickup hold from
another document, and p11's answer just repeated the question. It did fix q3 and gave fuller Hebrew
sentences. A confident wrong answer is the failure the brief warns about most, so the examples were
reverted.

### Run 8: figures must come from the cited passage
Tracing p9 showed retrieval was fine: the English "Return window" passage (14 days) was candidate #6.
The model answered `7 ימים`, the refund *payout* time from passage #5, while citing #6, and the number
check correctly abstained. One prompt rule ("copy every figure exactly as written in the passage you
cite") fixed it; repeating the question after the passages did not. q3 also now answers 9:30 to 19:00.

### Run 9: evidence check (second LLM call)
After the answer passes every check in code, a second short call sees only the question and the cited
passages. It writes `question_asks`, then `passage_is_about`, then `supported` (`verify_evidence` in
`qa_service.py`). A first version that named only the passage still accepted p11 ("30 ₪ per day", judged
supported). Making the model state both sides before judging caught it: "buy a sleeping bag" against
"the price of a sleeping bag for rental", so `supported=false` and the service abstains. All 18 pass, and
q1–q6 were checked by hand against their expected answers. Cost: one more short call per answered question
(about 10–30 s on CPU, not timed in the run); abstentions skip it.

## Open failures (run 9)

None on the 18 questions. Ollama crashed twice during the separate p11 experiments, when a second copy
of the embedding model was loaded next to the running API: memory is tight with `qwen3:4b`.

## Similarity floor (Phase 7, 2026-12-12)

`python scripts/calibrate_threshold.py` takes the top retrieval score (e5-small, per-language search)
for 37 answerable questions (the samples, the probes and 23 paraphrases written from the document
headings, in English, Hebrew and both directions across languages) and 16 off-topic ones (8 English,
8 Hebrew, including "hello" and keyboard mash).

| Group | n | Min | Max |
|---|---|---|---|
| Answerable | 37 | 0.806 | 0.935 |
| Near-miss (on topic, fact missing) | 4 | 0.767 | 0.885 |
| Off-topic | 16 | 0.731 | 0.815 |

The ranges overlap: "hello" (0.815) and "Explain quantum entanglement" (0.814) score above the lowest
answerable question, "How do I sign up for the navigation workshop?" (0.806). So the floor can't decide
answerability; it is only a cheap filter in front of the LLM. **`SIMILARITY_THRESHOLD=0.78`**: 0.025 below
the lowest answerable score, so it blocks none of the 37, and it stops 8 of the 16 off-topic questions
(and the Mitzpe Ramon weather probe, 0.767) without an LLM call. Everything above the floor still goes
through the LLM and the checks in code. 0.80 would block 4 more off-topic questions but leave only 0.006 of
headroom; a hidden answerable question just under the floor would lose a correct answer to save one LLM call.
rag-check with the floor on (run 10): 18/18, q1–q6 checked by reading against their expected answers.

## Latency: CPU cap on Ollama (run 11, 2026-12-12)

Same stack, same 18 questions, timed by rag-check (`/ask` round trip). Laptop with 8 cores; Ollama
limited to 4 GB in both runs, model loaded before the first question. Before: `OLLAMA_CPUS=4` (the old
default). After: no CPU cap (`OLLAMA_CPUS=0`, the new default). Both runs: 18/18.

| Question | Before (4-CPU cap) | After (no cap) | Result |
|---|---|---|---|
| q1 | 73 s | 21 s ¹ | ✅ |
| q2 | 52 s | 49 s | ✅ |
| q3 (he) | 60 s | 48 s | ✅ |
| q4 (he) | 67 s | 52 s | ✅ |
| q5 (EN question, HE doc) | 74 s | 52 s | ✅ |
| q6 (not in the documents) | 67 s | 49 s | ✅ abstains |
| p1 | 59 s | 49 s | ✅ |
| p2 | 60 s | 43 s | ✅ |
| p3 | 53 s | 37 s | ✅ |
| p4 | 63 s | 40 s | ✅ |
| p5 | 68 s | 49 s | ✅ |
| p6 | 66 s | 43 s | ✅ |
| p7 (he) | 69 s | 51 s | ✅ |
| p8 (he) | 68 s | 55 s | ✅ |
| p9 (he) | 51 s | 35 s | ✅ |
| p10 (not in the documents) | 45 s | 31 s | ✅ abstains |
| p11 (not in the documents) | 64 s | 38 s | ✅ abstains |
| p12 (off-topic) | 0 s | 1 s | ✅ abstains at the floor, no LLM call |
| **Mean** | **59 s** | **41 s** | |

¹ Flattered: the same q1 prompt had just been sent, so Ollama reused its prompt cache. Expect ~45–50 s.

About 1.4× faster. A single q1 timing before this (139 s capped, 53 s uncapped) suggested 2.6×; the full
run shows that one capped call was slowed by something else. Per answered question, the answer call takes
~30–40 s and the evidence check ~10–15 s uncapped.
