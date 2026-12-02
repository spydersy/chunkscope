"""Boundary-quality checks.

Each check looks for one common chunking bug and explains it in plain words.
Checks that need to know where the chunk sits in the source only run on
located chunks.
"""

from __future__ import annotations

import re

from .align import normalize
from .models import ChunkResult, Issue

_HEADING = re.compile(r"^#{1,6}\s+\S")
_FENCE = re.compile(r"^\s*(```|~~~)")
_TABLE_SEPARATOR = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$")
_SENTENCE_END = set(".!?:;…)]}\"'`|*>")


def check_chunk(result: ChunkResult, source: str | None, unit: str, max_size: int | None, min_size: int | None) -> list[Issue]:
    issues: list[Issue] = []
    text = result.chunk.text
    index = result.index

    def add(code: str, severity: str, message: str) -> None:
        issues.append(Issue(code, severity, message, index))  # type: ignore[arg-type]

    if not text.strip():
        add("empty", "error", "Empty chunk: it has no text to embed.")
        return issues

    if max_size is not None and result.size > max_size:
        add("over_limit", "error", f"{result.size} {unit}, over the limit of {max_size}. Embedding models truncate the rest.")
    if min_size is not None and result.size < min_size:
        add("under_limit", "warning", f"Only {result.size} {unit}, under the minimum of {min_size}. Tiny chunks carry little meaning.")

    if source is not None:
        if result.status == "unmatched":
            found = f" (only {result.match_ratio:.0%} of it matched)" if result.match_ratio else ""
            add("unmatched", "warning", f"Not found in the source text{found}, so it cannot be placed.")
        elif result.status == "partial":
            add(
                "partial",
                "info",
                f"Only {result.match_ratio:.0%} of the text was found in the source: the chunker transformed it "
                "(added headers or context, cleaned markup) or the source differs.",
            )
        if result.offsets_provided and result.status != "unmatched" and _mismatch(result):
            add("offset_mismatch", "warning", "The chunk's own offsets do not match the source; it was located by search instead.")

    lines = [line for line in text.splitlines() if line.strip()]
    if sum(1 for line in lines if _FENCE.match(line)) % 2:
        add("split_code_block", "warning", "Cuts a code block: the opening or closing ``` fence is in another chunk.")
    if lines and all(_HEADING.match(line) for line in lines):
        add("heading_only", "warning", "Contains only a heading: its content ended up in another chunk.")

    if source is not None and result.located:
        issues.extend(_boundary_issues(result, source, lines))
    return issues


def _mismatch(result: ChunkResult) -> bool:
    chunk = result.chunk
    return chunk.start != result.start or (chunk.end is not None and chunk.end != result.end)


def _boundary_issues(result: ChunkResult, source: str, lines: list[str]) -> list[Issue]:
    issues: list[Issue] = []
    start, end = result.start, result.end
    assert start is not None and end is not None

    def add(code: str, severity: str, message: str) -> None:
        issues.append(Issue(code, severity, message, result.index))  # type: ignore[arg-type]

    # A partial match has approximate boundaries (only some pieces were found),
    # so word and sentence cuts would be false positives there.
    exact = result.status in ("exact", "normalized")
    if exact and 0 < start < len(source) and source[start - 1].isalnum() and source[start].isalnum():
        add("starts_mid_word", "warning", "Starts in the middle of a word.")
    cut_word = exact and 0 < end < len(source) and source[end - 1].isalnum() and source[end].isalnum()
    if cut_word:
        add("ends_mid_word", "warning", "Ends in the middle of a word.")
    elif exact and lines and end < len(source):
        last = lines[-1].rstrip()
        newline = source.find("\n", end)
        rest_of_line = source[end : newline if newline >= 0 else len(source)]
        if last and last[-1] not in _SENTENCE_END and rest_of_line.strip():
            add("ends_mid_sentence", "info", "Ends in the middle of a sentence.")

    if lines and _is_table_row(lines[0]) and not (len(lines) > 1 and _TABLE_SEPARATOR.match(lines[1])):
        previous = _neighbour_line(source, start, -1)
        if previous is not None and _is_table_row(previous):
            add("starts_in_table", "warning", "Starts inside a table: these rows are separated from the table header.")
    if lines and _is_table_row(lines[-1]):
        following = _neighbour_line(source, end, +1)
        if following is not None and _is_table_row(following):
            add("ends_in_table", "warning", "Ends inside a table: the table continues in the next chunk.")
    return issues


def _is_table_row(line: str) -> bool:
    stripped = line.strip()
    return stripped.startswith("|") and stripped.count("|") >= 2


def _neighbour_line(source: str, position: int, direction: int) -> str | None:
    """The nearest non-blank line before (``-1``) or after (``+1``) a position.

    If the position is in the middle of a line, that line is the neighbour.
    Works with indices only, so large documents are not copied.
    """
    if direction < 0:
        line_start = source.rfind("\n", 0, position) + 1
        if source[line_start:position].strip():
            return source[line_start:position]
        end = line_start - 1  # the newline before the current line
        while end > 0:
            begin = source.rfind("\n", 0, end) + 1
            line = source[begin:end]
            if line.strip():
                return line
            end = begin - 1
        return None
    line_end = source.find("\n", position)
    if line_end < 0:
        line_end = len(source)
    if source[position:line_end].strip():
        return source[position:line_end]
    begin = line_end + 1
    while begin < len(source):
        end = source.find("\n", begin)
        if end < 0:
            end = len(source)
        line = source[begin:end]
        if line.strip():
            return line
        begin = end + 1
    return None


def duplicate_issues(results: list[ChunkResult]) -> list[Issue]:
    seen: dict[str, int] = {}
    issues = []
    for result in results:
        key = normalize(result.chunk.text)
        if not key:
            continue
        if key in seen:
            issues.append(
                Issue("duplicate", "info", f"Same text as chunk #{seen[key]}: it will be embedded and retrieved twice.", result.index)
            )
        else:
            seen[key] = result.index
    return issues
