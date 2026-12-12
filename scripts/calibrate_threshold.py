"""Measure top retrieval scores to calibrate SIMILARITY_THRESHOLD (docs/architecture.md §11).

Usage: python scripts/calibrate_threshold.py
Needs the index (scripts/build_index.py). No Ollama. Prints every top score, then the suggested
floor: just below the lowest answerable score, so the floor never blocks a real question.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings  # noqa: E402
from app.retrieval.vector_store import VectorStore  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
# Headroom below the lowest answerable score: hidden questions will score a little differently.
# Blocking a real question loses an answer; letting an off-topic one through only costs an LLM call.
MARGIN = 0.025

# Paraphrases written from the document headings, not from the sample questions (EN, HE, cross-language).
EXTRA_ANSWERABLE = [
    "Do you ship abroad?",
    "How can I track my order?",
    "My parcel arrived damaged, what should I do?",
    "Can I exchange a jacket for a different size?",
    "Which items can't be returned?",
    "What does the warranty not cover?",
    "Do I need a receipt for a warranty claim?",
    "How do I earn Summit Club points?",
    "What do members get on their birthday?",
    "How should I dry my tent after a trip?",
    "Where are your stores?",
    "Can I pay in instalments?",
    "Is there a deposit when renting gear?",
    "How do I sign up for the navigation workshop?",
    "מה שעות הפתיחה של הסניפים?",
    "יש חניה ליד החנות?",
    "אפשר לקבל חשבונית מס?",
    "כמה זמן לוקח תיקון?",
    "מה המדיניות אם מחזירים ציוד מושכר באיחור?",
    "איך פונים לשירות הלקוחות בוואטסאפ?",
    "מה צריך להביא לטיול הלילה במכתש רמון?",
    "מהי מדיניות ההחזרות שלכם?",
    "האם המוצרים של Ridgeline באחריות?",
]

# Nothing to do with an outdoor-gear help centre.
OFF_TOPIC = [
    "What is the capital of France?",
    "Write a Python function that sorts a list.",
    "Who won the 2018 World Cup?",
    "How do I bake sourdough bread?",
    "What is the square root of 144?",
    "Explain quantum entanglement.",
    "What's the best smartphone to buy this year?",
    "Translate 'good morning' into Japanese.",
    "מה בירת צרפת?",
    "איך מכינים חומוס בבית?",
    "מי כתב את התנ\"ך?",
    "מה המחיר של ביטקוין היום?",
    "כתוב לי שיר על הים",
    "מתי נוסדה מדינת ישראל?",
    "asdf qwerty zxcv",
    "hello",
]


def labelled_questions():
    sets = [ROOT / "questions.json", ROOT / ".claude/skills/rag-check/probes.json"]
    cases = [c for p in sets if p.exists() for c in json.loads(p.read_text(encoding="utf-8"))]
    answerable = [c["question"] for c in cases if c["answerable"]] + EXTRA_ANSWERABLE
    # Labelled unanswerable cases are mostly near-misses (on topic, fact missing): the LLM's job, not the floor's.
    near_miss = [c["question"] for c in cases if not c["answerable"]]
    return answerable, near_miss


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    store = VectorStore(settings.storage_dir, settings.embedding_model)
    answerable, near_miss = labelled_questions()
    groups = {"answerable": answerable, "near-miss": near_miss, "off-topic": OFF_TOPIC}
    top = {name: sorted((store.search(q, 1)[0][1], q) for q in qs) for name, qs in groups.items()}
    for name, scored in top.items():
        print(f"\n{name} ({len(scored)}): min {scored[0][0]:.3f}  max {scored[-1][0]:.3f}")
        for score, q in scored:
            print(f"  {score:.3f}  {q}")
    lowest_ok, highest_off = top["answerable"][0][0], top["off-topic"][-1][0]
    print(f"\nlowest answerable {lowest_ok:.3f}, highest off-topic {highest_off:.3f}, gap {lowest_ok - highest_off:+.3f}")
    print(f"suggested SIMILARITY_THRESHOLD={lowest_ok - MARGIN:.2f}")


if __name__ == "__main__":
    main()
