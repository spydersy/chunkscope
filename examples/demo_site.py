"""The full chunkscope demo: a fictional product's documentation, chunked three ways.

    python examples/demo_site.py [output.html]     # default: examples/output/demo.html

The corpus in examples/demo_corpus/ is synthetic: Quillstore is a fictional
key-value store. The three chunkers below are deliberately simple and each one
shows different chunkscope features:

- heading-aware: Markdown sections packed up to a word limit, headings kept as
  metadata (gaps), tables split with a repeated header (partial matches), code
  blocks never split (over the limit). Scored against a query with BM25.
- fixed-size: 780 characters with 130 overlap and exact offsets (overlaps, words,
  tables and code blocks cut in half).
- blocks: one chunk per blank-line block (heading-only, tiny, duplicate chunks,
  code blocks broken at blank lines).

A few mistakes are added on purpose so that every check appears in the report.
"""

from __future__ import annotations

import math
import re
import sys
from collections import Counter
from pathlib import Path

import chunkscope

HERE = Path(__file__).parent
CORPUS = HERE / "demo_corpus"
LIMIT = 120  # words
MINIMUM = 8  # words
QUERY = "How do I recover a node after a disk failure?"
DOC_TYPES = {
    "01_overview.md": "concepts",
    "02_installation.md": "guide",
    "03_storage_engine.md": "concepts",
    "04_replication.md": "concepts",
    "05_operations_runbook.md": "runbook",
    "06_api_reference.md": "reference",
    "07_release_notes.md": "release notes",
}

files = sorted(CORPUS.glob("*.md"))
texts = {path.name: path.read_text(encoding="utf-8") for path in files}


def words(text: str) -> int:
    return len(text.split())


# ── Chunker 1: heading-aware ──────────────────────────────────────────────────


def blocks_of(body: str) -> list[str]:
    """Blank-line blocks, keeping fenced code blocks whole."""
    blocks, current, fenced = [], [], False
    for line in body.split("\n"):
        if line.startswith("```"):
            fenced = not fenced
        if not line.strip() and not fenced:
            if current:
                blocks.append("\n".join(current))
                current = []
            continue
        current.append(line)
    if current:
        blocks.append("\n".join(current))
    return blocks


def split_table(table: str) -> list[str]:
    """Split a long table into pieces that each repeat the header rows."""
    rows = table.split("\n")
    header, body = rows[:2], rows[2:]
    pieces, current = [], []
    for row in body:
        if current and words("\n".join(header + current + [row])) > LIMIT:
            pieces.append("\n".join(header + current))
            current = []
        current.append(row)
    pieces.append("\n".join(header + current))
    return pieces


def sections_of(text: str) -> list[tuple[str, str]]:
    """(heading line, body) pairs. Lines starting with '#' inside code blocks are not headings."""
    sections: list[tuple[str, list[str]]] = []
    fenced = False
    for line in text.split("\n"):
        if line.startswith("```"):
            fenced = not fenced
        if not fenced and re.match(r"#{1,3} ", line):
            sections.append((line, []))
        elif sections:
            sections[-1][1].append(line)
    return [(heading, "\n".join(body)) for heading, body in sections]


def clean(block: str) -> str:
    """Collapse whitespace in paragraphs and lists, as many chunkers do (shows as 'normalized')."""
    if block.startswith(("|", "```", ">")):
        return block
    return " ".join(block.split())


def heading_aware(name: str, text: str) -> list[dict]:
    chunks = []
    path: list[str] = []
    for heading, body in sections_of(text):
        level = len(heading) - len(heading.lstrip("#"))
        path = path[: level - 1] + [heading.lstrip("# ").strip()]
        pieces: list[str] = []
        for block in blocks_of(body.strip()):
            if block.startswith("|") and words(block) > LIMIT:
                pieces.extend(split_table(block))
            else:
                pieces.append(clean(block))
        packed: list[str] = []
        for piece in pieces:
            if packed and words(packed[-1] + "\n\n" + piece) <= LIMIT and not piece.startswith("|"):
                packed[-1] += "\n\n" + piece
            else:
                packed.append(piece)
        for part, chunk in enumerate(packed):
            chunks.append({
                "text": chunk,
                "doc_id": name,
                "metadata": {
                    "section": path[1] if len(path) > 1 else path[0],
                    "doc_type": DOC_TYPES[name],
                    "heading_path": " > ".join(path),
                    "part": part,
                },
            })
    return chunks


# ── Chunker 2: fixed-size with overlap ────────────────────────────────────────


def fixed_size(name: str, text: str, size: int = 780, overlap: int = 130) -> list[dict]:
    step = size - overlap
    return [
        {"text": text[i : i + size], "start": i, "end": min(i + size, len(text)), "doc_id": name,
         "metadata": {"doc_type": DOC_TYPES[name]}}
        for i in range(0, len(text), step)
    ]


# ── Chunker 3: one chunk per blank-line block ─────────────────────────────────


def blank_line_blocks(name: str, text: str) -> list[dict]:
    return [
        {"text": block.strip(), "doc_id": name, "metadata": {"doc_type": DOC_TYPES[name]}}
        for block in text.split("\n\n")
    ]


# ── BM25: a small keyword retriever, standing in for your own ─────────────────


def bm25(chunks: list[dict], query: str, k1: float = 1.5, b: float = 0.75) -> list[float]:
    """Scores each chunk as it would be indexed: heading path + text."""
    tokenize = lambda text: re.findall(r"[a-z0-9]+", text.lower())  # noqa: E731
    docs = [tokenize(chunk["metadata"].get("heading_path", "") + " " + chunk["text"]) for chunk in chunks]
    average = sum(map(len, docs)) / len(docs)
    frequency = Counter(term for doc in docs for term in set(doc))
    terms = tokenize(query)
    scores = []
    for doc in docs:
        counts = Counter(doc)
        score = 0.0
        for term in terms:
            if term not in counts:
                continue
            idf = math.log(1 + (len(docs) - frequency[term] + 0.5) / (frequency[term] + 0.5))
            score += idf * counts[term] * (k1 + 1) / (counts[term] + k1 * (1 - b + b * len(doc) / average))
        scores.append(round(score, 3))
    return scores


# ── Build the runs ────────────────────────────────────────────────────────────

heading_run = [chunk for name, text in texts.items() if name != "07_release_notes.md" for chunk in heading_aware(name, text)]
fixed_run = [chunk for name, text in texts.items() for chunk in fixed_size(name, text)]
blocks_run = [chunk for name, text in texts.items() for chunk in blank_line_blocks(name, text)]

# Deliberate mistakes, so that every check shows up:
heading_run.append({  # a generated summary that is not in the source -> unmatched
    "text": "Summary: Quillstore keeps data in immutable segments and copies them to every peer for safety.",
    "doc_id": "01_overview.md", "metadata": {"section": "Summary (generated)", "doc_type": "concepts"},
})
heading_run.append({  # a chunk whose document is missing from the sources -> separate group
    "text": "The v1 API used XML payloads and has been removed.",
    "doc_id": "deprecated/v1_api.md", "metadata": {"section": "Legacy", "doc_type": "reference"},
})
fixed_run[3]["start"] += 7  # an off-by-seven bug in a chunker -> offset_mismatch
fixed_run[3]["end"] += 7
blocks_run.insert(5, {"text": "  ", "doc_id": "01_overview.md", "metadata": {"doc_type": "concepts"}})  # -> empty
for position, chunk in enumerate(blocks_run):  # a long table cut in half without its header -> split table
    if chunk["text"].startswith("| Option"):
        rows = chunk["text"].split("\n")
        half = len(rows) // 2
        blocks_run[position : position + 1] = [dict(chunk, text="\n".join(rows[:half])), dict(chunk, text="\n".join(rows[half:]))]
        break

output = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "output" / "demo.html"
result = chunkscope.compare(
    {
        f"heading-aware · {LIMIT} words": heading_run,
        "fixed-size · 780 chars, 130 overlap": fixed_run,
        "blank-line blocks": blocks_run,
    },
    sources=[{"id": name, "title": f"{name[:2]} · {text.splitlines()[0].lstrip('# ')}", "text": text} for name, text in texts.items()],
    token_counter=words,
    size_unit="words",
    max_tokens=LIMIT,
    min_tokens=MINIMUM,
    scores={f"heading-aware · {LIMIT} words": bm25(heading_run, QUERY)},
    query=QUERY,
    color_metadata=["section", "doc_type"],
    title="chunkscope demo · Quillstore docs (fictional)",
)
chunkscope.save(result, output)
summary = result.summary()
print(f"{output}: {summary['documents']} documents, {summary['chunks']} chunks, "
      f"{summary['errors']} errors, {summary['warnings']} warnings, {summary['infos']} infos")
print("checks:", ", ".join(sorted({issue.code for issue in result.issues})))
