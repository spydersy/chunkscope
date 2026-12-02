# Design decisions

## Text in, not files in

chunkscope visualizes the **text the chunker received**, not the original PDF, DOCX or HTML file. Every pipeline extracts text before chunking, so this one choice supports every file type, adds no parser dependencies, and shows extraction bugs (lost tables, merged columns, repeated headers and footers). Drawing chunks on rendered PDF pages needs page numbers and bounding boxes from the loader. That is planned as a later, separate view (Docling already provides them).

## One generic contract

Every input becomes a `Chunk(text, start?, end?, id?, parent_id?, doc_id?, metadata)`. Only `text` is required. Chunkers differ in what they produce (overlap, transformed text, hierarchy), not in what chunkscope needs from them. So there are no per-method features, only fidelity levels:

| Level | Input | Shown |
|---|---|---|
| exact | offsets that match the source | precise placement, overlaps, gaps |
| aligned | text only, or wrong offsets | located by search: `exact`, `normalized` (whitespace-insensitive) or `partial` |
| unplaced | text not found, or no source | listed, measured, checked |

## Adapters use duck typing

Frameworks are recognized by their attribute names (`page_content` + `metadata` for LangChain, `start_char_idx` for LlamaIndex, and so on). chunkscope never imports them. This means no dependency and no version conflict, and a missing framework cannot break anything. `framework=` overrides detection. Field names were checked against langchain-text-splitters, llama-index-core, haystack-ai 2.x and chonkie 1.7. The integration tests (`pytest -m integration`) catch renames.

Chunks are grouped by source document: LangChain `metadata["source"]` (+ `page`), LlamaIndex `ref_doc_id`, Haystack `meta["source_id"]`, Docling and Unstructured file names, dict `doc_id`/`source`. A document id can also match a source by its file name. A list of lists is paired with `sources` by position (Chonkie batches). Chunks that match no source are kept in a separate group and never dropped.

## Alignment algorithm

Chunks are assumed to be roughly in document order. Each search starts at the previous chunk's start (`cursor`), so overlapping and repeated text land on the right occurrence. The whole document is searched only if that fails. For each chunk, in order:

1. Provided offsets: accepted if `source[start:end]` equals the text (or equals it ignoring whitespace).
2. Exact substring search.
3. Whitespace-collapsed search, using an index that maps back to original offsets.
4. Piece-by-piece: lines (or 48-character windows for long single-line chunks) are searched in order, within a window of about twice the chunk length. Generic pieces such as `|---|` or code fences are skipped. If at least 50% of the text is found, the chunk is `partial`. This handles context headers added by the chunker and repeated table headers.

## Colourings

Each chunk carries one CSS class per colouring (`k1 z3 v2 r4 m0x2`), and the page switches colourings by changing `body[data-color]`. Nothing is recomputed in the browser, so switching is instant and works offline. Colours come from a validated palette, and each one has a single job:
- chunk: four hues, only to separate neighbours;
- size and score: one hue each, light to dark (blue and orange);
- issues: status colours, always with an icon and a label;
- metadata: eight categorical hues in fixed order, assigned in order of first appearance. Further values fold into "other", so a hue is never generated or reused.

Metadata keys are picked automatically when a field is present on at least half the chunks, varies within a document, and is not unique per chunk (an id).

## Privacy

The report is a single file. A `Content-Security-Policy` meta tag (`default-src 'none'`) stops the page from making any network request, and all text is HTML-escaped. The CLI's `--source-dir` never reads outside the given directory.

## Scope of 0.1

In: static report, all adapters above, the aligner, size statistics with pluggable tokenizers, boundary checks, CLI, Jupyter display.

Later: live-reload server (re-run a chunker function on refresh), side-by-side comparison of two chunkings, a retrieval overlay (highlight the chunks a query retrieved), PDF page view with bounding boxes, and a hierarchy view for parent and child chunks.
