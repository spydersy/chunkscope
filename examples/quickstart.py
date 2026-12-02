"""Visualize a hand-written chunker: no framework needed.

    python examples/quickstart.py
"""

from pathlib import Path

import chunkscope

text = (Path(__file__).parent.parent / "tests" / "fixtures" / "guide.md").read_text(encoding="utf-8")


def fixed_size(text: str, size: int = 400, overlap: int = 60) -> list[dict]:
    step = size - overlap
    return [{"text": text[i : i + size], "start": i, "end": min(i + size, len(text))} for i in range(0, len(text), step)]


result = chunkscope.report(
    fixed_size(text),
    source=text,
    max_tokens=380,
    title="Fixed-size chunks with overlap",
    output=Path(__file__).parent / "output" / "quickstart.html",
)
print(result.summary())
