# chunkscope API reference

Version 0.2.0. Everything listed here is public and covered by tests. Anything else in the package is internal and may change.

## At a glance

| Name | What it does | Returns |
|---|---|---|
| [`chunkscope.report()`](#chunkscopereport) | Analyze chunks and write the HTML report in one call | `Report` |
| [`chunkscope.analyze()`](#chunkscopeanalyze) | Analyze chunks without writing anything | `Report` |
| [`chunkscope.compare()`](#chunkscopecompare) | Analyze several chunkings of the same documents together | `Report` |
| [`chunkscope.save()`](#chunkscopesave) | Write a `Report` to an HTML file | `Path` |
| [`chunkscope.render_html()`](#chunkscoperender_html) | Render a `Report` as an HTML string | `str` |
| [`Report`](#report) | The analysis result: documents, chunks, issues, `summary()` | |
| [`Chunk`](#chunk) and other [data classes](#data-classes) | The generic chunk contract and the analysis results | |
| [`chunkscope.tokenizers`](#chunkscopetokenizers) | Size counters: characters, words, tiktoken, Hugging Face | counters |
| [`chunkscope.adapters`](#chunkscopeadapters) | Framework detection and conversion (advanced) | |
| [`chunkscope report` / `chunkscope compare`](#command-line) | The command line | exit code |

Typical flows:

```python
chunkscope.report(chunks, source=text)                 # one call: analyze + write HTML
result = chunkscope.analyze(chunks, source=text)       # analyze, inspect, then decide
chunkscope.save(result, "report.html")
result = chunkscope.compare({"a": chunks_a, "b": chunks_b}, source=text)   # several runs
```

---

## `chunkscope.report()`

```python
chunkscope.report(
    chunks, source=None, *,
    output="chunkscope-report.html", open_browser=False,
    **options,                       # every keyword argument of analyze()
) -> Report
```

Analyzes the chunks, writes the HTML report and returns the `Report`. It is `analyze()` followed by `save()`.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `chunks` | iterable | required | The chunks, in any [accepted format](#accepted-chunk-formats) |
| `source` | `str` or document | `None` | The text every chunk comes from (one document) |
| `output` | `str` or `Path` | `"chunkscope-report.html"` | Where to write the report. Missing folders are created |
| `open_browser` | `bool` | `False` | Open the report in the default browser after writing it |
| `**options` | | | `sources`, `framework`, `token_counter`, `size_unit`, `max_tokens`, `min_tokens`, `title`, `scores`, `query`, `color_by`, `color_metadata`, `theme`: see [`analyze()`](#chunkscopeanalyze) |

**Raises:** the same errors as `analyze()`, plus `OSError` if the file cannot be written.

**Usages**

```python
# Minimal: one document, any chunker
chunkscope.report(chunks, source=text)

# Choose the file and open it
chunkscope.report(chunks, source=text, output="reports/chunks.html", open_browser=True)

# Real token sizes and limits
from chunkscope.tokenizers import huggingface_counter
chunkscope.report(chunks, source=text,
                  token_counter=huggingface_counter("BAAI/bge-small-en-v1.5"),
                  max_tokens=512, min_tokens=20)

# Use the returned Report
result = chunkscope.report(chunks, source=text, max_tokens=512)
print(result.summary()["errors"], "errors")
```

---

## `chunkscope.analyze()`

```python
chunkscope.analyze(
    chunks, source=None, *,
    sources=None, framework=None,
    token_counter=None, size_unit=None, max_tokens=None, min_tokens=None,
    title="Chunking report",
    scores=None, query=None,
    color_by=None, color_metadata=None, theme="auto",
) -> Report
```

Groups the chunks by document, places each chunk in its source text, measures sizes, runs the [checks](#checks), computes coverage, gaps and overlaps, and returns a `Report`. Nothing is written to disk.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `chunks` | iterable | required | The chunks, in any [accepted format](#accepted-chunk-formats). A list of lists means one list of chunks per document |
| `source` | `str` or document | `None` | The text of a single document. Every chunk is placed in it |
| `sources` | mapping or list | `None` | Several documents, in any [accepted format](#accepted-source-formats). Chunks are matched to them by document id. Cannot be combined with `source` |
| `framework` | `str` | `None` | Skip auto-detection: `"text"`, `"dict"`, `"langchain"`, `"llamaindex"`, `"haystack"`, `"chonkie"`, `"docling"`, `"unstructured"` or `"generic"` |
| `token_counter` | callable or tokenizer | `None` | How to measure sizes: any `callable(str) -> int`, or a tokenizer with `encode()`. See [tokenizers](#chunkscopetokenizers). Default: characters |
| `size_unit` | `str` | `"tokens"` with a counter, else `"chars"` | The unit shown in the report |
| `max_tokens` | `int` | `None` | Chunks larger than this are flagged as `over_limit` errors |
| `min_tokens` | `int` | `None` | Chunks smaller than this are flagged as `under_limit` warnings |
| `title` | `str` | `"Chunking report"` | Report title |
| `scores` | list or mapping | `None` | Retrieval scores: a list aligned with the chunks (input order), or a mapping `{position: score}` or `{chunk id: score}` for a subset. `None` entries mean "not scored" |
| `query` | `str` | `None` | The query the scores belong to, shown in the report |
| `color_by` | `str` | `"score"` if any chunk is scored, else `"chunk"` | The colouring the report opens with: `"chunk"`, `"size"`, `"issues"`, `"score"` or `"meta:<key>"` |
| `color_metadata` | `str` or list | picked automatically | Metadata keys offered as colourings (up to four) |
| `theme` | `str` | `"auto"` | `"auto"` (follow the system), `"light"` or `"dark"` |

**Returns:** a [`Report`](#report).

**Raises**

| Error | When |
|---|---|
| `TypeError` | `chunks` is a single string or dict; a chunk has an unsupported type; `token_counter` returns something other than an `int` |
| `ValueError` | `source` and `sources` are both given; a dict chunk has no text; unknown `framework`, `theme` or `color_by`; `scores` has the wrong length or names a missing id or position; a list of lists does not have one list per source |

**Usages**

```python
# 1. Plain strings: the simplest input; chunks are located in the text by search
result = chunkscope.analyze(["First chunk ...", "Second chunk ..."], source=text)

# 2. Dicts with offsets and metadata: exact placement
result = chunkscope.analyze(
    [{"text": text[0:500], "start": 0, "end": 500, "metadata": {"section": "Intro"}},
     {"text": text[450:950], "start": 450, "end": 950, "metadata": {"section": "Setup"}}],
    source=text,
)

# 3. Framework objects and their source documents (several documents)
chunks = splitter.split_documents(docs)              # LangChain
result = chunkscope.analyze(chunks, sources=docs)

# 4. One list of chunks per document, paired with the sources by position
result = chunkscope.analyze([chunker(t) for t in texts], sources=texts)

# 5. Sizes in your embedding model's tokens, with limits
result = chunkscope.analyze(chunks, source=text, token_counter=model.tokenizer,
                            max_tokens=512, min_tokens=20)

# 6. What does a query retrieve? One score per chunk, from your retriever
scores = [cosine(query_vector, v) for v in chunk_vectors]
result = chunkscope.analyze(chunks, source=text, scores=scores, query="How do I reset?")

# 7. Scores for a few chunks only, by position or by chunk id
result = chunkscope.analyze(chunks, source=text, scores={0: 0.91, 7: 0.84})

# 8. Open the report coloured by a metadata field, in dark mode
result = chunkscope.analyze(chunks, source=text, color_by="meta:section", theme="dark")

# 9. No source at all: chunks are listed, measured and checked, not placed
result = chunkscope.analyze(chunks)
```

---

## `chunkscope.compare()`

```python
chunkscope.compare(
    runs, source=None, *,
    sources=None, title="Chunking comparison",
    **options,                       # analyze() options; scores is per run
) -> Report
```

Analyzes several chunkings ("runs") of the same documents and merges them into one `Report`. The report adds a table comparing the runs, groups documents by run in the navigation, and gives every document a **Compare runs** tab with the chunk map of each run on the same scale.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `runs` | mapping | required | `{label: chunks}`, one entry per run. Labels are shown in the report |
| `source` / `sources` | | `None` | As in `analyze()`, shared by every run |
| `title` | `str` | `"Chunking comparison"` | Report title |
| `scores` | mapping | `None` | `{run label: scores}`: retrieval scores for some runs, in any form `analyze()` accepts |
| `**options` | | | Every other `analyze()` keyword argument, applied to every run |

**Returns:** a [`Report`](#report) whose `runs` lists the labels and whose documents carry their `run`.

**Raises:** `ValueError` if `runs` is empty or not a mapping, or if `scores` is not keyed by run labels; otherwise as `analyze()`.

**Usages**

```python
# Two splitter settings
result = chunkscope.compare(
    {"500 / 50": RecursiveCharacterTextSplitter(chunk_size=500, chunk_overlap=50,
                                                add_start_index=True).split_documents(docs),
     "1000 / 100": RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=100,
                                                  add_start_index=True).split_documents(docs)},
    sources=docs, max_tokens=512,
)
chunkscope.save(result, "compare.html")

# A sweep of sizes for your own chunker
runs = {f"limit {n}": my_chunker(text, limit=n) for n in (200, 400, 800)}
chunkscope.save(chunkscope.compare(runs, source=text), "sweep.html")

# Different strategies, with retrieval scores for one of them
result = chunkscope.compare({"fixed": fixed, "semantic": semantic}, source=text,
                            scores={"semantic": semantic_scores}, query=query)
```

---

## `chunkscope.save()`

```python
chunkscope.save(result, output="chunkscope-report.html", open_browser=False) -> Path
```

Writes a `Report` as one self-contained HTML file and returns its path. Missing folders are created.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `result` | `Report` | required | From `analyze()` or `compare()` |
| `output` | `str` or `Path` | `"chunkscope-report.html"` | File to write; `~` is expanded |
| `open_browser` | `bool` | `False` | Open the file in the default browser |

**Usages**

```python
result = chunkscope.analyze(chunks, source=text)
path = chunkscope.save(result, "reports/chunks.html")

# The display settings can be changed before saving
result.theme = "dark"
result.color_by = "size"
chunkscope.save(result, "reports/chunks-dark.html", open_browser=True)
```

---

## `chunkscope.render_html()`

```python
chunkscope.render_html(result) -> str
```

Returns the complete HTML page as a string, for when you store or serve the report yourself. The page includes a Content-Security-Policy that blocks all network requests.

**Usages**

```python
# Serve it from your own web app (FastAPI)
@app.get("/debug/chunks", response_class=HTMLResponse)
def chunks_page():
    return chunkscope.render_html(chunkscope.analyze(load_chunks(), sources=load_docs()))

# Store it somewhere else
blob.write(chunkscope.render_html(result).encode("utf-8"))
```

In Jupyter you do not need it: a `Report` displays itself inline (`result` as the last line of a cell).

---

## `Report`

The result of `analyze()` and `compare()`.

| Attribute | Type | Description |
|---|---|---|
| `title` | `str` | Report title |
| `documents` | `list[DocumentResult]` | One per document (per run, for `compare()`) |
| `chunks` | `list[ChunkResult]` | Every chunk of every document (property) |
| `issues` | `list[Issue]` | Every issue, document-level and chunk-level (property) |
| `size_unit` | `str` | `"chars"`, `"tokens"`, `"words"`… |
| `max_size` / `min_size` | `int` or `None` | The limits used for the checks |
| `frameworks` | `list[str]` | The chunk formats that were detected |
| `query` | `str` or `None` | The retrieval query, if any |
| `runs` | `list[str]` | Run labels (`compare()` only) |
| `color_by` | `str` | Initial colouring; can be changed before `save()` |
| `color_metadata` | `list[str]` | Metadata keys offered as colourings |
| `theme` | `str` | `"auto"`, `"light"` or `"dark"`; can be changed before `save()` |

### `Report.summary()`

Returns the headline numbers as a dict:

| Key | Meaning |
|---|---|
| `documents`, `chunks` | Counts |
| `size_unit` | Unit of the sizes below |
| `min_size`, `median_size`, `max_size` | Chunk size statistics |
| `over_limit` | Chunks larger than `max_tokens` (0 without a limit) |
| `errors`, `warnings`, `infos` | Issue counts by severity |
| `coverage` | Lowest document coverage (0 to 1), or `None` without sources |

**Usages**

```python
result = chunkscope.analyze(chunks, sources=docs, max_tokens=512)

# A quality gate in your tests
def test_chunking():
    summary = result.summary()
    assert summary["errors"] == 0
    assert summary["coverage"] > 0.99

# List the problems
for issue in result.issues:
    if issue.severity == "error":
        print(issue.code, issue.chunk, issue.message)

# The largest chunks, with their document
for doc in result.documents:
    biggest = max(doc.chunks, key=lambda c: c.size, default=None)
    if biggest:
        print(doc.title, biggest.index, biggest.size)
```

---

## Data classes

### `Chunk`

The generic contract every input is converted to. Only `text` is required. You can pass `Chunk` objects directly.

| Field | Type | Description |
|---|---|---|
| `text` | `str` | The chunk text |
| `start`, `end` | `int` or `None` | Character offsets in the source (`end` exclusive). Exact placement when they match |
| `id` | `str` or `None` | Your chunk id; usable as a key in `scores` |
| `parent_id` | `str` or `None` | For hierarchical chunkers |
| `doc_id` | `str` or `None` | Which source document the chunk comes from |
| `metadata` | `dict` | Anything; shown in the chunk card and usable as a colouring |
| `score` | `float` or `None` | Retrieval score |

```python
from chunkscope import Chunk
chunkscope.report([Chunk("Intro text", start=0, end=10, metadata={"page": 1})], source=text)
```

### `SourceDocument`

`id`, `text`, `title` (optional). Normally built for you from `source=` or `sources=`.

### `ChunkResult`

A chunk after analysis: `index` (position in its document), `chunk` (the `Chunk`), `size` (in `size_unit`), `chars`, `status` (`"exact"`, `"normalized"`, `"partial"`, `"unmatched"` or `"no_source"`), `start`/`end` (where it was placed), `match_ratio`, `offsets_provided`, `issues`, `score`, `rank` (1 is the best score in the report), and `located` (property: placed or not).

### `DocumentResult`

`id`, `title`, `text`, `chunks`, `issues` (document-level only), `all_issues` (document and chunk issues), `gaps` and `overlaps` (lists of `(start, end)` character ranges), `coverage` (0 to 1, or `None` without text) and `run` (for `compare()`).

### `Issue`

`code` (see [checks](#checks)), `severity` (`"error"`, `"warning"` or `"info"`), `message` (plain-language explanation) and `chunk` (index in its document, or `None` for document-level issues).

---

## Accepted chunk formats

Detected automatically; pass `framework=` to skip detection.

| Input | Detected by | Fields read |
|---|---|---|
| `str` | type | the text |
| `dict` | type | text: `text`, `content`, `page_content`, `chunk` or `body`; offsets: `start`/`end`, `start_index`/`end_index`, `start_char_idx`/`end_char_idx`, `split_idx_start`; document: `doc_id`, `source`, `document_id`, `source_id`, `file`, `filename`…; `id`, `parent_id`, `metadata` (or `meta`), `score`. Other keys become metadata |
| LangChain `Document` | `page_content` + `metadata` | `metadata["start_index"]` (with `add_start_index=True`), document `metadata["source"]` (+ `page`) |
| LlamaIndex `TextNode` | `start_char_idx` or `get_content` + `node_id` | `start_char_idx`/`end_char_idx`, `ref_doc_id`, parent relationship |
| Haystack `Document` | `content` + `meta` | `meta["split_idx_start"]`, `meta["source_id"]`, `score` |
| Chonkie `Chunk` | `text` + `start_index` + `end_index` | offsets, `token_count`, `metadata` |
| Docling `DocChunk` | `text` + `meta.headings` / `meta.doc_items` | headings, page numbers, file name (no offsets) |
| Unstructured element | `text` + `metadata.to_dict()` | page number, file name, category (no offsets) |
| Any object with `.text` | `text` attribute | `start`/`end`, `id`, `doc_id`, `metadata` attributes when present |
| `(chunk, score)` tuple | 2-tuple ending in a number | the chunk as above, plus the score (LangChain `similarity_search_with_score`) |
| LlamaIndex `NodeWithScore` | `node` + `score` | the node as above, plus the score |
| list of lists | every item is a list | one list of chunks per document, paired with `sources` by position |

## Accepted source formats

| `source=` (one document) | `sources=` (several) |
|---|---|
| a string | `{id: text}` mapping |
| a LangChain, LlamaIndex or Haystack document | a list of strings (ids `document 1`, `document 2`…) |
| | a list of dicts `{"id", "text", "title"}` |
| | a list of LangChain, LlamaIndex or Haystack documents (ids match their chunks) |

Chunks find their document by `doc_id`, then by file name (`docs/guide.md` matches `guide.md`). Chunks that match no source are kept in a separate group, `(chunks without a matching source)`.

## Checks

| Code | Severity | Meaning |
|---|---|---|
| `over_limit` | error | Larger than `max_tokens` |
| `empty` | error | No text |
| `under_limit` | warning | Smaller than `min_tokens` |
| `gaps` | warning | Source text in no chunk (document level) |
| `no_chunks` | warning | A document produced no chunks (document level) |
| `split_code_block` | warning | A code fence opened or closed in another chunk |
| `starts_in_table` / `ends_in_table` | warning | Table rows separated from their header or from the rest of the table |
| `starts_mid_word` / `ends_mid_word` | warning | The boundary cuts a word |
| `heading_only` | warning | Only a heading |
| `unmatched` | warning | Not found in the source |
| `offset_mismatch` | warning | The chunk's own offsets point to other text |
| `ends_mid_sentence` | info | The boundary falls inside a sentence |
| `partial` | info | The chunker transformed the text; only part was found |
| `duplicate` | info | Same text as an earlier chunk |
| `no_source` | info | No source text, so chunks are not placed (document level) |

## Colourings

| `color_by` | Shows |
|---|---|
| `"chunk"` | Alternating colours to tell neighbours apart |
| `"size"` | Small to large (blue); over `max_tokens` in red |
| `"issues"` | Worst issue per chunk: info, warning, error |
| `"score"` | Low to high retrieval score (orange); unscored chunks dimmed |
| `"meta:<key>"` | One colour per value of a metadata field (eight colours, then "other") |

Metadata keys are offered automatically when a field is present on at least half the chunks, varies within a document, and is not unique per chunk. Use `color_metadata=` to choose them.

---

## `chunkscope.tokenizers`

```python
from chunkscope.tokenizers import characters, words, tiktoken_counter, huggingface_counter, as_counter, from_spec
```

| Function | Returns | Description |
|---|---|---|
| `characters(text)` | `int` | Length in characters (the default) |
| `words(text)` | `int` | Whitespace-separated words |
| `tiktoken_counter(encoding="cl100k_base")` | counter | tiktoken encoding or model name. Needs `pip install "chunkscope[tiktoken]"` |
| `huggingface_counter(name, add_special_tokens=False)` | counter | Hugging Face tokenizer by model name, via `tokenizers` (or `transformers`). Needs `pip install "chunkscope[hf]"`; downloads the tokenizer files on first use |
| `as_counter(obj)` | counter | Turns a callable or any tokenizer with `encode()` (tiktoken, `tokenizers`, `transformers`, a sentence-transformers model) into a counter. Used internally for `token_counter=` |
| `from_spec(spec)` | `(counter, unit)` | Parses the CLI form: `chars`, `words`, `tiktoken:<encoding>`, `hf:<model>` |

**Usages**

```python
chunkscope.report(chunks, source=text, token_counter=tiktoken_counter("cl100k_base"), max_tokens=8191)
chunkscope.report(chunks, source=text, token_counter=huggingface_counter("BAAI/bge-small-en-v1.5"), max_tokens=512)
chunkscope.report(chunks, source=text, token_counter=words, size_unit="words", max_tokens=300)
chunkscope.report(chunks, source=text, token_counter=SentenceTransformer("all-MiniLM-L6-v2"))   # its tokenizer
chunkscope.report(chunks, source=text, token_counter=lambda t: len(my_tokenizer(t)))
```

---

## `chunkscope.adapters`

Advanced: what `analyze()` uses to read your inputs. Useful to debug how an object is understood.

| Function | Returns | Description |
|---|---|---|
| `detect(obj)` | `str` | The detected format name, or `TypeError` if unsupported |
| `to_chunk(obj, framework=None)` | `(Chunk, str)` | One input converted to a `Chunk`, with the format used |
| `to_sources(sources)` | `list[SourceDocument]` | The `sources=` argument normalized |

```python
from chunkscope.adapters import detect, to_chunk
detect(chunks[0])                 # 'langchain'
chunk, name = to_chunk(chunks[0])
print(chunk.start, chunk.doc_id, chunk.metadata)
```

---

## Command line

```text
chunkscope report  CHUNKS            [options]    one chunking
chunkscope compare CHUNKS CHUNKS...  [options]    several chunkings; each file name is a run label
chunkscope --version
```

`CHUNKS` is a JSON Lines file (one chunk object per line) or a JSON list, with the same fields as [dict chunks](#accepted-chunk-formats), including `score`.

| Option | Description |
|---|---|
| `-s, --source FILE` | A source document; repeat for several. Chunks match it by `doc_id`/`source` or file name; a single source takes every chunk without a document id |
| `--source-dir DIR` | Read the sources named by the chunks' `doc_id`/`source`, inside `DIR` only |
| `-o, --output FILE` | Report path (default `chunkscope-report.html`) |
| `--title TEXT` | Report title |
| `--tokenizer SPEC` | `chars` (default), `words`, `tiktoken:<encoding>`, `hf:<model>` |
| `--max-tokens N`, `--min-tokens N` | Size limits |
| `--color-by MODE` | `chunk`, `size`, `issues`, `score` or `meta:<key>` |
| `--theme auto\|light\|dark` | Report theme |
| `--query TEXT` | The query behind the chunks' `score` values |
| `--fail-on error\|warning` | Exit with status 3 when issues of that severity (or worse) exist |
| `--open` | Open the report in the browser |

| Exit code | Meaning |
|---|---|
| 0 | Report written |
| 1 | Error (unreadable file, invalid JSON, bad option value…), explained on stderr |
| 2 | Usage error |
| 3 | `--fail-on` threshold reached (the report is still written) |

**Usages**

```bash
chunkscope report chunks.jsonl --source guide.md --open
chunkscope report chunks.jsonl --source-dir docs/ --tokenizer hf:BAAI/bge-small-en-v1.5 --max-tokens 512
chunkscope report hits.jsonl --source guide.md --query "how do I reset?"        # chunks with "score"
chunkscope compare small.jsonl large.jsonl --source guide.md --color-by size
chunkscope report chunks.jsonl --source-dir docs/ --max-tokens 512 --fail-on error   # in CI
```
