# The chunkscope report

Every call to `report()`, `save()` or the command line produces the same thing: one HTML page that shows your chunks in their documents. This guide explains what is on it and how to work with it. To follow along, run `python examples/demo_site.py` and open `examples/output/demo.html`.

## One file, offline

- **Self-contained:** styles, scripts and data are inside the `.html` file. There is nothing to install and no server to run: open it in any modern browser, by double-clicking it or with `open_browser=True` / `--open`.
- **Offline by design:** a Content-Security-Policy blocks every network request, so the page works without internet and cannot send your text anywhere, even when opened on another computer.
- **Contains your text:** the source documents and every chunk are inside the file. Share it like the documents themselves, for example as a CI artifact or an attachment to a pull request in a private repository, and keep it out of public repositories.
- **Size:** roughly the size of your documents, multiplied by the number of runs in a comparison. Thousands of chunks are fine; for very large corpora, report on a sample or per folder.

## Anatomy of the page

```
┌──────────────┬────────────────────────────────────────────────┐
│ ① Navigation │ guide.md                                       │
│   Overview   │ ② [chunks] [median] [max] [coverage] [issues]  │
│   guide.md ▲3│ ③ Source | Chunks | Issues | Compare runs      │
│   api.md     │ ④ Colour by ▾  ■ ■ ■ ■ legend                  │
│   faq.md  ▲1 │ ⑤ ▬▬▬▬▬▬   ▬▬▬▬▬▬   ▬▬▬▬  (chunk map)        │
│              │       ▬▬▬▬▬▬▬              ·gap                │
│              │ ⑥ #0 Fresh beans matter more than …            │
│              │    …roasted within [four weeks] brewing.       │
│              │    ## Grind size            ┌───────────────┐  │
│              │                             │ ⑦ #1 exact 212 │  │
│              │                             └───────────────┘  │
└──────────────┴────────────────────────────────────────────────┘
```

1. **Navigation:** Overview, then every document (grouped by run in a comparison), with its chunk count and ▲ the number of errors and warnings. The theme button switches automatic, light and dark.
2. **Tiles:** headline numbers for the page: chunks, median and largest size, coverage, overlapping regions, errors and warnings.
3. **Tabs:** Source, Chunks, Issues, and Compare runs in a comparison.
4. **Colour by:** switches the colouring of the chunk map and the source text: chunk, size, issues, retrieval score or a metadata field. The legend next to it explains the colours.
5. **Chunk map:** the whole document as a strip: one bar per chunk, overlapping chunks on extra rows, gaps marked in red underneath. Click a bar to open its chunk.
6. **Source text:** the document as the chunker received it, each chunk highlighted in place, with a `#n` marker where it starts. Click any text to open its chunk.
7. **Chunk panel:** the card of the selected chunk: status, size, offsets, issues, metadata and full text. Escape or × closes it.

## The overview page

| Part | What it tells you |
|---|---|
| Tiles | Documents and chunks; median, smallest and largest size; chunks over the limit; the **lowest** coverage of any document; errors and warnings |
| Chunk size distribution | A histogram with the limit as a dashed line; bars over the limit are red. Hover a bar for its range and count. Look for long tails and spikes of tiny chunks |
| Retrieval | Only with scores: the query and the ten best chunks, with rank, score, document and the start of their text. Each row opens the chunk in place |
| Runs | Only in a comparison: one row per run with chunk count, median and largest size, chunks over the limit, lowest coverage, errors and warnings |
| Documents | One row per document: chunks, chunks placed, median and largest size, coverage, errors and warnings |
| Issues by type | Every check that fired, with its severity, count and an example message |

## A document page

**Source** shows the document as the chunker received it:

| You see | It means |
|---|---|
| Coloured text with a `#n` marker | Chunk *n* starts here and covers the coloured text. With "Colour by: Chunk", neighbouring chunks alternate colours |
| Text in two colours, in a dashed box | An **overlap**: the text belongs to two or more chunks. Top half: the earlier chunk's colour; bottom half: the next one's |
| Red text | A **gap**: no chunk contains this text, so it can never be retrieved. Expected for headings kept as metadata; a problem for real content |
| A dashed underline | A **partial** match: the chunker changed the text, so only part of the chunk is found here |
| A note above the text | Chunks that could not be placed, with links to their cards |

Click coloured text to open its chunk; in an overlap, click again to cycle through the chunks that share it. **Colour by** recolours the text and the chunk map: by size to spot oversized chunks, by issues to see where the problems are, by score to see what a query retrieved, or by a metadata field to check that sections and pages survived chunking.

**Chunks** lists one card per chunk:
- **Header:** `#n`; the placement status (`exact`, `normalized`, `partial`, `unmatched`, `no source`; hover for an explanation); the size, red when over the limit, with a bar against the limit; the character range; the retrieval rank and score; *show in source*.
- **Issues** of the chunk, each with a plain-language explanation.
- **Metadata** (collapsed): your metadata plus id, parent id, document id and the offsets the chunker gave.
- **Text:** the full chunk, exactly as it will be embedded.

*Show only chunks with errors or warnings* filters the cards; with scores, *Order: retrieval rank* sorts them as the retriever ranked them.

**Issues** lists every finding for the document, worst first, each linked to its chunk. **Compare runs** (comparisons only) shows the chunk map of every run for this document on the same scale, with each run's numbers.

## Links to any view

| Address | Opens |
|---|---|
| `#overview` | The overview page |
| `#d4` | Document 4 (counted from 0, in navigation order), on its first tab |
| `#d4:chunks`, `#d4:issues`, `#d4:compare` | A specific tab |
| `#d4:c2` | Chunk 2 of document 4, selected and highlighted in the source |
| `#d4:chunks:c2` | The card of chunk 2 in the Chunks tab |

Clicking text updates the address, so the link in the address bar always points to the chunk you are looking at.

## How to use it

**Tune a chunker.** Change one setting, regenerate, refresh:
1. Check the overview: errors, chunks over the limit, the histogram, the lowest coverage.
2. Open the worst document from the Documents table and set *Colour by* to *Issues*.
3. Click the red and amber text, read what is wrong, fix the chunker, run again.

**Triage issues.** In *Issues by type*, decide which checks matter for your data. Gaps from dropped headings, or `ends_mid_sentence` with a fixed-size chunker, may be acceptable; `over_limit`, `split_code_block` and content gaps rarely are.

**Debug retrieval.** Score every chunk for a query that returns a bad answer, not only the top results. The Retrieval table shows what was found; colouring by score shows what sits next to it and how far the right passage ranked. A relevant chunk with a low score points to the embedding or the chunk boundaries; a correct chunk ranked first points to the generation step.

**Choose settings.** Run `compare()` over a few sizes or strategies, read the Runs table first, then open a difficult document's Compare tab to see how each run cuts it.

**Keep it in CI.** Generate the report with `--fail-on error` and keep the HTML file as a build artifact: when the check fails, the report shows exactly why.
