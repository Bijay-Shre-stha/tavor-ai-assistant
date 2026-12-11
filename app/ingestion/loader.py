import re
from dataclasses import dataclass
from pathlib import Path

HEBREW_WORD = re.compile(r"[֐-׿]+")
LATIN_WORD = re.compile(r"[A-Za-z]+")


def detect_language(text: str) -> str:
    """'he' if Hebrew words outnumber Latin words, else 'en'. Used for documents and questions.

    Counts words, not letters, so a Hebrew question with an English brand name
    ("מה זה Ridgeline?") is still Hebrew.
    """
    return "he" if len(HEBREW_WORD.findall(text)) > len(LATIN_WORD.findall(text)) else "en"


@dataclass
class Document:
    name: str  # file name, returned to clients as sources[].document
    language: str
    text: str


def load_documents(directory: Path) -> list[Document]:
    if not directory.is_dir():
        raise FileNotFoundError(f"Documents folder not found: {directory.resolve()}")
    files = sorted(directory.glob("*.md"))
    if not files:
        raise FileNotFoundError(f"No .md files in {directory.resolve()}")

    documents = []
    for path in files:
        # utf-8-sig tolerates a BOM; text mode turns CRLF into \n so passages match across OSes.
        text = path.read_text(encoding="utf-8-sig")
        if not text.strip():
            raise ValueError(f"Document is empty: {path.name}")
        documents.append(Document(path.name, detect_language(text), text))
    return documents
