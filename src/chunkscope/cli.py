"""Command line: ``chunkscope report chunks.jsonl --source doc.md``.

Chunk files are JSON Lines (one chunk object per line) or a JSON list. Each
chunk needs a text field (``text``, ``content`` or ``page_content``) and may
have offsets (``start``/``end``), an ``id``, ``metadata`` and a document id
(``doc_id`` or ``source``) that matches a source file name.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .analyze import analyze, compare
from .api import DEFAULT_OUTPUT, save
from .tokenizers import from_spec


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.command not in ("report", "compare"):
        parser.print_help()
        return 2
    try:
        return _report(args)
    except (OSError, ValueError, TypeError, ImportError) as error:
        print(f"chunkscope: error: {error}", file=sys.stderr)
        return 1


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="chunkscope", description="Visualize RAG chunking as an offline HTML report.")
    parser.add_argument("--version", action="version", version=f"chunkscope {__version__}")
    commands = parser.add_subparsers(dest="command")
    report = commands.add_parser("report", help="build an HTML report from a chunks file")
    report.add_argument("chunks", type=Path, help="chunks as JSON Lines (.jsonl) or a JSON list (.json)")
    _common(report)
    compare_cmd = commands.add_parser("compare", help="compare several chunkings of the same documents")
    compare_cmd.add_argument("chunks", type=Path, nargs="+", help="one chunks file per run; the file name is the run label")
    _common(compare_cmd)
    return parser


def _common(report: argparse.ArgumentParser) -> None:
    report.add_argument("-s", "--source", type=Path, action="append", default=[], help="source document (repeat for several)")
    report.add_argument("--source-dir", type=Path, help="directory where the chunks' doc_id / source paths are found")
    report.add_argument("-o", "--output", type=Path, default=Path(DEFAULT_OUTPUT), help=f"output file (default: {DEFAULT_OUTPUT})")
    report.add_argument("--title", default="Chunking report")
    report.add_argument("--tokenizer", default="chars", help="chars (default), words, tiktoken:<encoding>, hf:<model>")
    report.add_argument("--max-tokens", type=int, help="flag chunks larger than this")
    report.add_argument("--min-tokens", type=int, help="flag chunks smaller than this")
    report.add_argument("--fail-on", choices=("error", "warning"), help="exit with status 3 if issues of this severity (or worse) exist")
    report.add_argument("--color-by", help="initial colouring: chunk, size, issues, score or meta:<key> (switchable in the report)")
    report.add_argument("--theme", choices=("auto", "light", "dark"), default="auto")
    report.add_argument("--query", help="the query that produced the chunks' \"score\" values")
    report.add_argument("--open", action="store_true", help="open the report in the browser")


def _report(args: argparse.Namespace) -> int:
    files = args.chunks if isinstance(args.chunks, list) else [args.chunks]
    runs = {path.stem: _read_chunks(path) for path in files}
    if len(runs) != len(files):
        raise ValueError("compare: give each chunks file a different name; the file name is the run label")
    every_chunk = [chunk for chunks in runs.values() for chunk in chunks]
    sources: dict[str, str] | None = None
    if args.source:
        sources = {str(path): path.read_text(encoding="utf-8") for path in args.source}
    if args.source_dir:
        sources = dict(sources or {})
        sources.update(_read_source_dir(args.source_dir, every_chunk))

    counter, unit = from_spec(args.tokenizer)
    options = dict(
        sources=sources,
        token_counter=counter,
        size_unit=unit,
        max_tokens=args.max_tokens,
        min_tokens=args.min_tokens,
        title=args.title,
        query=args.query,
        color_by=args.color_by,
        theme=args.theme,
    )
    if args.command == "compare":
        result = compare(runs, **options)
    else:
        result = analyze(next(iter(runs.values())), **options)
    path = save(result, args.output, open_browser=args.open)
    summary = result.summary()
    print(
        f"{path}: {summary['documents']} document(s), {summary['chunks']} chunks, "
        f"{summary['errors']} error(s), {summary['warnings']} warning(s)"
    )
    if args.fail_on == "error" and summary["errors"]:
        return 3
    if args.fail_on == "warning" and (summary["errors"] or summary["warnings"]):
        return 3
    return 0


def _read_chunks(path: Path) -> list[Any]:
    text = path.read_text(encoding="utf-8")
    stripped = text.lstrip()
    if stripped.startswith("["):
        data = json.loads(text)
        if not isinstance(data, list):
            raise ValueError(f"{path}: expected a JSON list of chunks")
        return data
    chunks = []
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            chunks.append(json.loads(line))
        except json.JSONDecodeError as error:
            raise ValueError(f"{path}:{number}: invalid JSON ({error.msg})") from None
    return chunks


def _read_source_dir(directory: Path, chunks: list[Any]) -> dict[str, str]:
    """Read the source files that the chunks refer to, relative to ``directory``."""
    if not directory.is_dir():
        raise ValueError(f"{directory} is not a directory")
    root = directory.resolve()
    found: dict[str, str] = {}
    for chunk in chunks:
        if not isinstance(chunk, dict):
            continue
        meta = chunk.get("metadata") or {}
        key = chunk.get("doc_id") or chunk.get("source") or meta.get("source")
        if not key or key in found:
            continue
        path = (root / str(key)).resolve()
        if root not in path.parents and path != root:  # never read outside the directory
            continue
        if path.is_file():
            found[str(key)] = path.read_text(encoding="utf-8")
    return found
