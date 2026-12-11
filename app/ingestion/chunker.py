"""Split Markdown documents into one chunk per heading section.

The documents are small (260-400 words) with short sections (30-80 words), so a section is
already one topic. Each chunk starts with its heading path ("Title > Section > Subsection")
so a short section like "Costs 25 NIS." still says what it is about. Tables stay whole.
"""
import re
from dataclasses import dataclass

from app.ingestion.loader import Document

HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
ITALIC_ONLY = re.compile(r"^\*[^*].*\*$")  # a line like "*This is a note.*"
# ponytail: sections are never split; the largest is 93 words, well inside E5's 512-token limit.
# If much longer documents arrive, split long sections at blank lines (tables have none inside).


@dataclass
class Chunk:
    chunk_id: str
    document: str
    language: str
    section: str  # heading path
    text: str  # heading path + body: embedded, and returned as sources[].passage


def chunk_document(doc: Document) -> list[Chunk]:
    title = ""
    path: list[str] = []  # headings below the title, by level
    sections: list[tuple[str, list[str]]] = []  # (heading path, body lines)
    body: list[str] = []

    def close():
        if any(line.strip() for line in body):
            sections.append((" > ".join([title, *path]) if title else " > ".join(path), body.copy()))
        body.clear()

    for line in doc.text.split("\n"):
        m = HEADING.match(line)
        if not m:
            # The intro's italic line is a note about the hiring exercise, not help-centre content.
            if not path and ITALIC_ONLY.match(line.strip()):
                continue
            body.append(line)
            continue
        close()
        level, text = len(m.group(1)), m.group(2)
        if level == 1:
            title, path = text, []
        else:
            path = path[: level - 2] + [text]

    close()

    return [
        Chunk(
            chunk_id=f"{doc.name}#{i}",
            document=doc.name,
            language=doc.language,
            section=section,
            # Strip only blank lines at the ends; the body text stays exactly as written.
            text=f"{section}\n\n" + "\n".join(lines).strip("\n"),
        )
        for i, (section, lines) in enumerate(sections)
    ]


def chunk_documents(docs: list[Document]) -> list[Chunk]:
    return [chunk for doc in docs for chunk in chunk_document(doc)]
