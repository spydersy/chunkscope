"""Locate chunks inside their source text.

Chunks arrive at one of three fidelity levels:

1. with character offsets that match the source -> ``exact``;
2. with text only (or wrong offsets) -> chunkscope searches the source:
   exact substring, then whitespace-insensitive (``normalized``), then
   piece by piece (``partial``) for chunks whose text was transformed
   (added context headers, repeated table headers, cleaned markup...);
3. text that cannot be found -> ``unmatched``: listed and measured, never placed.

Chunks are assumed to be roughly in document order. The search starts from
the previous chunk's start, so overlapping chunks and repeated text land on
the right occurrence, and falls back to the whole document otherwise.
"""

from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass

from .models import AlignStatus, Chunk

PARTIAL_THRESHOLD = 0.5  # share of a chunk's text that must be found for "partial"
_MIN_PIECE_ALNUM = 4  # pieces with fewer letters/digits ("|---|", "```") are too generic
_WINDOW = 48  # piece length for chunks without useful line breaks


@dataclass
class Alignment:
    status: AlignStatus
    start: int | None = None
    end: int | None = None
    ratio: float = 0.0  # share of the chunk's text found in the source
    offsets_provided: bool = False
    offsets_mismatch: bool = False  # offsets were given but did not match the source


class _Normalized:
    """The source with whitespace runs collapsed, mapped back to original offsets."""

    def __init__(self, text: str) -> None:
        chars: list[str] = []
        positions: list[int] = []
        for index, char in enumerate(text):
            if char.isspace():
                if chars and chars[-1] == " ":
                    continue
                char = " "
            chars.append(char)
            positions.append(index)
        self.text = "".join(chars)
        self.positions = positions

    def find(self, needle: str, start: int = 0, end: int | None = None) -> tuple[int, int] | None:
        """Find a normalized needle; ``start``/``end`` are offsets in the original text."""
        if not needle:
            return None
        lo = bisect_left(self.positions, start)
        hi = len(self.text) if end is None else bisect_left(self.positions, end)
        found = self.text.find(needle, lo, hi)
        if found < 0:
            return None
        return self.positions[found], self.positions[found + len(needle) - 1] + 1


def normalize(text: str) -> str:
    return " ".join(text.split())


class Aligner:
    """Aligns the chunks of one document, in order."""

    def __init__(self, source: str) -> None:
        self.source = source
        self._normalized: _Normalized | None = None
        self.cursor = 0

    @property
    def normalized(self) -> _Normalized:
        if self._normalized is None:
            self._normalized = _Normalized(self.source)
        return self._normalized

    def align(self, chunk: Chunk) -> Alignment:
        result = self._align(chunk)
        if result.start is not None:
            self.cursor = result.start + 1
        return result

    def _align(self, chunk: Chunk) -> Alignment:
        text = chunk.text
        provided = chunk.start is not None
        if not text.strip():
            return Alignment("unmatched", offsets_provided=provided)

        if provided:
            start = chunk.start
            end = chunk.end if chunk.end is not None else start + len(text)
            if 0 <= start <= end <= len(self.source):
                window = self.source[start:end]
                if window == text:
                    return Alignment("exact", start, end, 1.0, offsets_provided=True)
                if normalize(window) == normalize(text):
                    return Alignment("normalized", start, end, 1.0, offsets_provided=True)

        found = self._search(text)
        found.offsets_provided = provided
        found.offsets_mismatch = provided
        return found

    def _search(self, text: str) -> Alignment:
        for origin in dict.fromkeys((self.cursor, 0)):
            position = self.source.find(text, origin)
            if position >= 0:
                return Alignment("exact", position, position + len(text), 1.0)

        needle = normalize(text)
        for origin in dict.fromkeys((self.cursor, 0)):
            span = self.normalized.find(needle, origin)
            if span:
                return Alignment("normalized", span[0], span[1], 1.0)

        # Prefer a match after the previous chunk (document order); search the
        # whole document only if that fails, so text repeated earlier (such as a
        # table header the chunker copied) does not pull the span backwards.
        best = Alignment("unmatched")
        for origin in dict.fromkeys((self.cursor, 0)):
            candidate = self._partial(text, origin)
            if candidate.status == "partial":
                return candidate
            if candidate.ratio > best.ratio:
                best = candidate
        return best

    def _partial(self, text: str, origin: int) -> Alignment:
        pieces = _pieces(text)
        total = sum(len(piece) for piece in pieces)
        if not total:
            return Alignment("unmatched")

        limit = 2 * len(text) + 200  # how far the matched pieces may spread
        first = last = None
        matched = 0
        copied = 0  # pieces found elsewhere in the source, such as a repeated table header
        position = origin
        for piece in pieces:
            window_end = None if first is None else min(len(self.source), first + limit)
            span = self._find_piece(piece, position, window_end)
            if span is None:
                if self._find_piece(piece, 0, None) is not None:
                    copied += len(piece)
                continue
            if first is None:
                first = span[0]
            last = span[1]
            position = span[1]
            matched += len(piece)

        # Copied text counts as "from the source" for the decision, but only the
        # contiguous matched pieces are highlighted and reported as the ratio.
        ratio = matched / total
        if first is None or (matched + copied) / total < PARTIAL_THRESHOLD:
            return Alignment("unmatched", ratio=ratio)
        return Alignment("partial", first, last, ratio)

    def _find_piece(self, piece: str, start: int, end: int | None) -> tuple[int, int] | None:
        position = self.source.find(piece, start, end if end is not None else len(self.source))
        if position >= 0:
            return position, position + len(piece)
        return self.normalized.find(normalize(piece), start, end)


def _pieces(text: str) -> list[str]:
    """Lines of the chunk; long lines are cut into windows so a partial match is still found."""
    pieces: list[str] = []
    for line in text.splitlines():
        line = normalize(line)
        if len(line) > 2 * _WINDOW:
            pieces.extend(line[i : i + _WINDOW].strip() for i in range(0, len(line), _WINDOW))
        else:
            pieces.append(line)
    return [piece for piece in pieces if sum(c.isalnum() for c in piece) >= _MIN_PIECE_ALNUM]


def align_chunks(source: str, chunks: list[Chunk]) -> list[Alignment]:
    """Align every chunk of one document, in order."""
    aligner = Aligner(source)
    return [aligner.align(chunk) for chunk in chunks]
