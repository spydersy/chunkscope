"""Every visualization option on one sample document.

    python examples/visual_options.py      # writes examples/output/compare.html and retrieval.html
"""

import re
from pathlib import Path

import chunkscope

HERE = Path(__file__).parent
text = (HERE.parent / "tests" / "fixtures" / "guide.md").read_text(encoding="utf-8")


def fixed_size(size: int, overlap: int) -> list[dict]:
    step = size - overlap
    return [{"text": text[i : i + size], "start": i, "end": min(i + size, len(text))} for i in range(0, len(text), step)]


def by_heading() -> list[dict]:
    chunks = []
    for section in re.split(r"\n(?=## )", text):
        heading, _, body = section.partition("\n")
        for paragraph in body.strip().split("\n\n"):  # one chunk per paragraph, tagged with its section
            chunks.append({"text": paragraph.strip(), "metadata": {"section": heading.lstrip("# ")}})
    return chunks


# 1. Compare three chunkings of the same document; colour by section metadata.
chunkscope.save(
    chunkscope.compare(
        {"fixed 300/50": fixed_size(300, 50), "fixed 600/0": fixed_size(600, 0), "paragraphs": by_heading()},
        source=text,
        token_counter=lambda t: len(t.split()),
        size_unit="words",
        max_tokens=80,
        title="Three chunkings of guide.md",
    ),
    HERE / "output" / "compare.html",
)

# 2. A query's scores over every chunk (a toy word-overlap score stands in for your retriever).
query = "how fine should I grind for espresso"
chunks = by_heading()
words = set(query.lower().split())
scores = [len(words & set(re.findall(r"[a-z]+", c["text"].lower()))) / len(words) for c in chunks]
chunkscope.report(chunks, source=text, scores=scores, query=query, title="What does the query retrieve?",
                  output=HERE / "output" / "retrieval.html")
print("wrote examples/output/compare.html and retrieval.html")
