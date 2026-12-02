# Changelog

## 0.2.1 (2026-12-02)

- Official documentation at [belarif.com/chunkscope](https://belarif.com/chunkscope), linked from the package metadata and the README. No code changes.

## 0.2.0 (2026-12-02)

First public release.

### Visualization options

- **Colour by** menu in the report: chunk, size, issues, retrieval score, or a metadata field (8 categorical colours plus "other"). `color_by=` sets the initial colouring; `color_metadata=` chooses the metadata fields (picked automatically otherwise).
- **Chunk map**: a bird's-eye strip per document, with overlaps on extra rows and gaps marked; click a bar to jump to its chunk.
- **Retrieval overlay**: `scores=` and `query=`, or scored inputs directly (`(chunk, score)` pairs, LlamaIndex `NodeWithScore`, Haystack `Document.score`, dicts with `"score"`). Ranked table in the overview and a "retrieval rank" order for chunk cards.
- **Compare runs**: `chunkscope.compare({label: chunks})` and `chunkscope compare a.jsonl b.jsonl`. Runs table in the overview and a Compare tab per document.
- **Theme**: `theme="auto" | "light" | "dark"` and a toggle in the report.
- CLI: `--color-by`, `--theme`, `--query`.
- Fix: the report no longer fails when embedded in a sandboxed iframe.
- `compare()` accepts `scores={run label: scores}` to show retrieval for one run.
- Overlaps drawn in both chunks' colours with a dashed outline (clearer in dark mode).
- Aligner: text copied from elsewhere in the source (a repeated table header) now counts towards a partial match, and chunks are matched line by line, so a header plus a single row is no longer "unmatched".
- Full demo: `examples/demo_site.py` on a synthetic 7-document corpus in `examples/demo_corpus/`.

### Core

- `chunkscope.report()` / `analyze()` / `save()`, plus a `chunkscope report` CLI with JSONL/JSON input and `--fail-on` for CI.
- Adapters for strings, dicts, LangChain, LlamaIndex, Haystack, Chonkie, Docling and Unstructured (duck-typed, no imports).
- Alignment at three fidelity levels: exact offsets, search (exact, whitespace-normalized, partial), unplaced.
- Coverage, gaps and overlaps; size statistics with pluggable tokenizers (tiktoken, Hugging Face, any callable).
- Checks: size limits, empty chunks, gaps, split code blocks, split tables, mid-word and mid-sentence cuts, heading-only chunks, wrong offsets, transformed text, duplicates.
- Offline, single-file HTML report with source, chunk and issue views; Jupyter display.
