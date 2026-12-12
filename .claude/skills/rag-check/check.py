"""POST every question in questions.json + probes.json to /ask and grade the responses.

Usage: python .claude/skills/rag-check/check.py [--url URL] [--only questions|probes] [--id q3]
Stdlib only. Exits 1 if any check fails.
"""
import argparse
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

SKILL = Path(__file__).parent
ROOT = SKILL.parents[2]
HEBREW = re.compile(r"[֐-׿]")
LATIN = re.compile(r"[A-Za-z]")


def lang_of(text):
    # ponytail: script-ratio heuristic; good enough to separate en/he.
    he, la = len(HEBREW.findall(text)), len(LATIN.findall(text))
    if he == la == 0:
        return None  # a bare figure ("30 ₪") has no language: don't fail it
    return "he" if he > la else "en"


def norm(text):
    return re.sub(r"(?<=\d),(?=\d)", "", text)  # "6,000" -> "6000"


def grade(case, resp):
    """Return a list of failure strings (empty = pass)."""
    fails = []
    if set(resp) != {"answer", "answerable", "sources"}:
        return [f"top-level fields {sorted(resp)}"]
    srcs = resp["sources"]
    if not isinstance(resp["answer"], str) or not isinstance(resp["answerable"], bool) or not isinstance(srcs, list):
        return ["wrong field types"]
    if len(srcs) > 5:
        fails.append(f"{len(srcs)} sources (>5)")
    if any(set(s) != {"document", "passage"} for s in srcs):
        fails.append("source object fields wrong")
    if resp["answerable"] != case["answerable"]:
        fails.append(f"answerable={resp['answerable']}, expected {case['answerable']}")
    if lang_of(resp["answer"]) not in (None, case["language"]):
        fails.append(f"answer language {lang_of(resp['answer'])}, expected {case['language']}")
    if case["answerable"]:
        docs = [s.get("document") for s in srcs]
        if case["source_document"] not in docs:
            fails.append(f"{case['source_document']} not in sources {docs}")
        elif docs[0] != case["source_document"]:
            fails.append(f"WARN expected doc ranked #{docs.index(case['source_document']) + 1}, not #1")
        missing = [e for e in case.get("expect", []) if e not in norm(resp["answer"])]
        if missing:
            fails.append(f"answer missing {missing}")
    elif srcs:
        fails.append(f"WARN abstained but returned {len(srcs)} sources")
    return fails


def ask(url, question):
    req = urllib.request.Request(url, json.dumps({"question": question}).encode(),
                                 {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=660) as r:
        return json.load(r)


def load_cases(only):
    cases = []
    if only != "probes":
        qs = json.loads((ROOT / "questions.json").read_text(encoding="utf-8"))
        for q in qs:  # questions.json has expected_answer, not key facts: graded by reading
            cases.append({**q, "set": "questions"})
    if only != "questions":
        cases += [{**p, "set": "probes"} for p in json.loads((SKILL / "probes.json").read_text(encoding="utf-8"))]
    return cases


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8000/ask")
    ap.add_argument("--only", choices=["questions", "probes"])
    ap.add_argument("--id")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    cases = [c for c in load_cases(a.only) if not a.id or c["id"] == a.id]
    hard_fail, times = 0, []
    for c in cases:
        start = time.perf_counter()
        try:
            resp = ask(a.url, c["question"])
            fails = grade(c, resp)
        except Exception as e:  # connection refused, 500, bad JSON
            resp, fails = {}, [f"request failed: {e}"]
        times.append(time.perf_counter() - start)
        hard = [f for f in fails if not f.startswith("WARN")]
        hard_fail += bool(hard)
        mark = "FAIL" if hard else ("warn" if fails else "ok")
        print(f"[{mark:4}] {c['id']:4} {c['language']} {times[-1]:5.0f}s {c['question']}")
        print(f"        answer: {resp.get('answer', '-')!r}")
        if c.get("expected_answer"):
            print(f"        expect: {c['expected_answer']!r}")
        print(f"        docs:   {[s.get('document') for s in resp.get('sources', [])]}")
        for f in fails:
            print(f"        - {f}")
    print(f"\n{len(cases) - hard_fail}/{len(cases)} passed")
    print(f"latency: min {min(times):.0f}s, mean {sum(times) / len(times):.0f}s, max {max(times):.0f}s")
    sys.exit(1 if hard_fail else 0)


def _selftest():
    ok = {"answer": "Standard delivery costs 25 NIS.", "answerable": True,
          "sources": [{"document": "en_02_shipping_policy.md", "passage": "..."}]}
    case = {"language": "en", "answerable": True, "source_document": "en_02_shipping_policy.md", "expect": ["25"]}
    assert grade(case, ok) == []
    assert grade({**case, "language": "he"}, ok)[0].startswith("answer language")
    assert grade({**case, "language": "he"}, {**ok, "answer": "25 ₪"}) == []  # bare figure: any language
    assert "answer missing" in grade({**case, "expect": ["6000"]}, ok)[0]
    assert grade({**case, "expect": ["6000"]}, {**ok, "answer": "6,000 NIS"}) == []
    assert grade(case, {**ok, "extra": 1})[0].startswith("top-level")
    neg = {"language": "en", "answerable": False}
    assert grade(neg, {"answer": "Not in the documents.", "answerable": False, "sources": []}) == []
    print("selftest ok")


if __name__ == "__main__":
    _selftest() if "--selftest" in sys.argv else main()
