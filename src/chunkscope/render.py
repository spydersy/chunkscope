"""Render a ``Report`` as one self-contained, offline HTML page.

The page loads nothing from the network: CSS and JavaScript are inline, and a
Content-Security-Policy forbids every external request, so chunk text never
leaves the machine even if the file is opened on another computer.
"""

from __future__ import annotations

import html
import json
import math
from typing import Any

from . import __version__
from .analyze import segments
from .colors import Palette
from .models import ChunkResult, DocumentResult, Issue, Report

e = html.escape

CSP = "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:"
_SEVERITY_LABEL = {"error": "✕ error", "warning": "▲ warning", "info": "ℹ info"}
_SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}
_STATUS_HELP = {
    "exact": "found exactly in the source",
    "normalized": "found when ignoring whitespace differences",
    "partial": "only part of the text was found; the chunker transformed it",
    "unmatched": "not found in the source",
    "no_source": "no source text to place it in",
}
_METADATA_VALUE_LIMIT = 400
_LANE_HEIGHT = 11  # px per row of the chunk map
_MAX_LANES = 6
_TOP_RETRIEVED = 10


def render_html(report: Report) -> str:
    """Return the complete HTML page for a report."""
    palette = Palette(report)
    nav = _nav(report)
    views = [_overview(report)] + [_document_view(report, palette, number, doc) for number, doc in enumerate(report.documents)]
    theme = f' data-theme="{e(report.theme)}"' if report.theme != "auto" else ""
    return (
        f"<!doctype html><html lang=\"en\"{theme}><head><meta charset=\"utf-8\">"
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<meta http-equiv="Content-Security-Policy" content="{CSP}">'
        '<meta name="referrer" content="no-referrer">'
        f"<title>{e(report.title)}</title><style>{CSS}{palette.css()}</style></head><body data-color=\"{palette.initial()}\">"
        f'<div class="layout">{nav}<main>{"".join(views)}</main></div>'
        '<aside id="drawer" hidden><button type="button" class="close" aria-label="Close">×</button><div class="body"></div></aside>'
        f"<script>{JS}</script></body></html>"
    )


def render_notebook(report: Report, height: int = 720) -> str:
    """Embed the report in an iframe for Jupyter (isolated from the notebook's own styles)."""
    page = render_html(report)
    return (
        f'<iframe srcdoc="{html.escape(page, quote=True)}" sandbox="allow-scripts" '
        f'style="width:100%;height:{height}px;border:1px solid #ddd;border-radius:8px"></iframe>'
    )


# ── Layout pieces ─────────────────────────────────────────────────────────────


def _nav(report: Report) -> str:
    links = []
    current_run = None
    for number, doc in enumerate(report.documents):
        if report.runs and doc.run != current_run:
            current_run = doc.run
            links.append(f'<div class="group">Run: {e(str(doc.run))}</div>')
        flagged = sum(1 for issue in doc.all_issues if issue.severity != "info")
        flag = f'<span class="flag" title="{flagged} errors or warnings">▲ {flagged}</span>' if flagged else ""
        links.append(
            f'<a class="file" data-view="d{number}" href="#d{number}"><span class="name">{e(doc.title)}</span>'
            f'{flag}<span class="count">{len(doc.chunks)}</span></a>'
        )
    heading = "" if report.runs else f'<div class="group">Documents ({len(report.documents)})</div>'
    return (
        f'<nav><div class="brand">{e(report.title)}<small>chunkscope {__version__} · offline report</small>'
        '<button type="button" class="theme" title="Switch between automatic, light and dark theme">Theme: auto</button></div>'
        '<a class="file" data-view="overview" href="#overview">Overview</a>'
        f'{heading}{"".join(links)}</nav>'
    )


def _overview(report: Report) -> str:
    summary = report.summary()
    unit = report.size_unit
    tiles = [
        ("documents", summary["documents"]),
        ("chunks", summary["chunks"]),
        (f"median {unit}", _number(summary["median_size"])),
        (f"min – max {unit}", f'{summary["min_size"]} – {summary["max_size"]}'),
    ]
    if report.max_size:
        tiles.append((f"over {report.max_size}", summary["over_limit"]))
    if summary["coverage"] is not None:
        tiles.append(("lowest coverage", f'{summary["coverage"]:.1%}'))
    tiles.append(("errors · warnings", f'{summary["errors"]} · {summary["warnings"]}'))

    sources = ", ".join(report.frameworks) or "none"
    parts = [
        '<section class="view" id="v-overview">',
        f"<h1>{e(report.title)}</h1>",
        f'<div class="sub">Chunk format: {e(sources)} · sizes in {e(unit)}'
        + (f" · limit {report.max_size}" if report.max_size else "")
        + "</div>",
        _tiles(tiles),
    ]
    sizes = [chunk.size for chunk in report.chunks]
    if len(sizes) >= 2:
        parts.append('<h2>Chunk size distribution</h2>' + _histogram(sizes, unit, report.max_size))

    if any(chunk.score is not None for chunk in report.chunks):
        parts.append(_retrieval(report))
    if report.runs:
        parts.append("<h2>Runs</h2>" + _runs_table(report))
    parts.append("<h2>Documents</h2>" + _documents_table(report))
    parts.append("<h2>Issues by type</h2>" + _issue_summary(report))
    parts.append("</section>")
    return "".join(parts)


def _retrieval(report: Report) -> str:
    ranked = sorted((c for c in report.chunks if c.rank is not None), key=lambda c: c.rank)  # type: ignore[arg-type, return-value]
    where = {id(chunk): (number, doc) for number, doc in enumerate(report.documents) for chunk in doc.chunks}
    rows = []
    for chunk in ranked[:_TOP_RETRIEVED]:
        number, doc = where[id(chunk)]
        preview = " ".join(chunk.chunk.text.split())
        preview = preview if len(preview) <= 140 else preview[:139] + "…"
        target = f"#d{number}:c{chunk.index}" if chunk.located else f"#d{number}:chunks:c{chunk.index}"
        rows.append(
            f'<tr><td class="num">{chunk.rank}</td><td class="num">{chunk.score:.4g}</td>'
            f'<td><a href="{target}">{e(doc.title)} #{chunk.index}</a>{_run_tag(doc)}</td><td class="preview">{e(preview)}</td></tr>'
        )
    query = f'<p class="query">Query: <q>{e(report.query)}</q></p>' if report.query else ""
    more = len(ranked) - _TOP_RETRIEVED
    note = f'<p class="sub">{more} more scored chunk(s). Colour by "Retrieval score" to see them all in context.</p>' if more > 0 else ""
    return (
        f'<h2>Retrieval</h2>{query}<div class="scroll"><table class="grid"><thead><tr><th class="num">Rank</th>'
        f'<th class="num">Score</th><th>Chunk</th><th>Text</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>{note}'
    )


def _runs_table(report: Report) -> str:
    rows = []
    for run in report.runs:
        docs = [doc for doc in report.documents if doc.run == run]
        sizes = sorted(chunk.size for doc in docs for chunk in doc.chunks)
        counts = _severity_counts([issue for doc in docs for issue in doc.all_issues])
        coverages = [doc.coverage for doc in docs if doc.coverage is not None]
        over = sum(size > report.max_size for size in sizes) if report.max_size else None
        first = report.documents.index(docs[0]) if docs else 0
        rows.append(
            f'<tr><td><a href="#d{first}">{e(run)}</a></td><td class="num">{len(sizes)}</td>'
            f'<td class="num">{_number(_median(sizes)) if sizes else "–"}</td><td class="num">{sizes[-1] if sizes else "–"}</td>'
            f'<td class="num">{"–" if over is None else over}</td>'
            f'<td class="num">{f"{min(coverages):.1%}" if coverages else "–"}</td>'
            f'<td class="num">{counts["error"] or ""}</td><td class="num">{counts["warning"] or ""}</td></tr>'
        )
    unit = e(report.size_unit)
    return (
        '<div class="scroll"><table class="grid"><thead><tr><th>Run</th><th class="num">Chunks</th>'
        f'<th class="num">Median {unit}</th><th class="num">Max</th><th class="num">Over limit</th>'
        '<th class="num">Lowest coverage</th><th class="num">Errors</th><th class="num">Warnings</th></tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table></div>'
    )


def _documents_table(report: Report) -> str:
    rows = []
    for number, doc in enumerate(report.documents):
        sizes = sorted(chunk.size for chunk in doc.chunks)
        median = _number(_median(sizes)) if sizes else "–"
        biggest = sizes[-1] if sizes else 0
        level = _size_level(biggest, report)
        counts = _severity_counts(doc.all_issues)
        coverage = f"{doc.coverage:.1%}" if doc.coverage is not None else "–"
        placed = sum(1 for chunk in doc.chunks if chunk.located)
        rows.append(
            f'<tr><td><a href="#d{number}">{e(doc.title)}</a>{_run_tag(doc)}</td><td class="num">{len(doc.chunks)}</td>'
            f'<td class="num">{placed}</td><td class="num">{median}</td>'
            f'<td class="num">{_pill(str(biggest), level) if sizes else "–"}</td><td class="num">{coverage}</td>'
            f'<td class="num">{counts["error"] or ""}</td><td class="num">{counts["warning"] or ""}</td></tr>'
        )
    return (
        '<div class="scroll"><table class="grid"><thead><tr><th>Document</th><th class="num">Chunks</th>'
        f'<th class="num">Placed</th><th class="num">Median {e(report.size_unit)}</th><th class="num">Max</th>'
        '<th class="num">Coverage</th><th class="num">Errors</th><th class="num">Warnings</th></tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table></div>'
    )


def _issue_summary(report: Report) -> str:
    groups: dict[str, list[Issue]] = {}
    for issue in report.issues:
        groups.setdefault(issue.code, []).append(issue)
    if not groups:
        return '<p class="sub">No issues found.</p>'
    ordered = sorted(groups.items(), key=lambda item: (_SEVERITY_ORDER[item[1][0].severity], -len(item[1])))
    rows = "".join(
        f'<tr><td>{_severity_pill(items[0].severity)}</td><td><code>{e(code)}</code></td>'
        f'<td class="num">{len(items)}</td><td>{e(items[0].message)}</td></tr>'
        for code, items in ordered
    )
    return (
        '<div class="scroll"><table class="grid"><thead><tr><th>Severity</th><th>Check</th><th class="num">Count</th>'
        f'<th>Example</th></tr></thead><tbody>{rows}</tbody></table></div>'
    )


def _run_tag(doc: DocumentResult) -> str:
    return f' <span class="pill">{e(doc.run)}</span>' if doc.run is not None else ""


def _siblings(report: Report, doc: DocumentResult) -> list[tuple[int, DocumentResult]]:
    """The same document in every run (for the Compare tab)."""
    if not report.runs:
        return []
    found = [(n, d) for n, d in enumerate(report.documents) if d.id == doc.id and d.text is not None]
    return found if len(found) > 1 else []


def _document_view(report: Report, palette: Palette, number: int, doc: DocumentResult) -> str:
    sizes = sorted(chunk.size for chunk in doc.chunks)
    unit = report.size_unit
    tiles = [
        ("chunks", len(doc.chunks)),
        (f"median {unit}", _number(_median(sizes)) if sizes else "–"),
        (f"max {unit}", sizes[-1] if sizes else "–"),
    ]
    if doc.coverage is not None:
        tiles.append(("coverage", f"{doc.coverage:.1%}"))
        tiles.append(("overlapping regions", len(doc.overlaps)))
    counts = _severity_counts(doc.all_issues)
    tiles.append(("errors · warnings", f'{counts["error"]} · {counts["warning"]}'))

    has_source = doc.text is not None
    siblings = _siblings(report, doc)
    tabs = ([("source", "Source")] if has_source else []) + [
        ("chunks", f"Chunks ({len(doc.chunks)})"),
        ("issues", f"Issues ({len(doc.all_issues)})"),
    ] + ([("compare", f"Compare runs ({len(siblings)})")] if siblings else [])
    tab_links = "".join(f'<a data-tab="{key}" href="#d{number}:{key}">{label}</a>' for key, label in tabs)
    panes = []
    if has_source:
        panes.append(f'<div class="pane" data-tab="source">{_source_pane(palette, number, doc)}</div>')
    panes.append(f'<div class="pane" data-tab="chunks">{_chunks_pane(report, number, doc)}</div>')
    panes.append(f'<div class="pane" data-tab="issues">{_issues_pane(number, doc)}</div>')
    if siblings:
        panes.append(f'<div class="pane" data-tab="compare">{_compare_pane(report, palette, number, siblings)}</div>')
    return (
        f'<section class="view" id="v-d{number}" data-default="{tabs[0][0]}" hidden>'
        f'<h1>{e(doc.title)}{_run_tag(doc)}</h1>'
        + (f'<div class="sub">{e(doc.id)}</div>' if doc.id != doc.title else "")
        + _tiles(tiles)
        + f'<div class="tabs">{tab_links}</div>{_colorbar(palette) if has_source else ""}{"".join(panes)}</section>'
    )


def _colorbar(palette: Palette) -> str:
    options = "".join(f'<option value="{mode}">{e(label)}</option>' for mode, label in palette.modes())
    return (
        f'<div class="colorbar"><label>Colour by <select class="color-select">{options}</select></label>'
        f'<div class="legends">{palette.legends()}</div></div>'
    )


def _chunk_map(palette: Palette, number: int, doc: DocumentResult) -> str:
    """Bird's-eye view: every placed chunk as a bar along the document, overlaps on extra rows."""
    length = len(doc.text or "")
    placed = sorted((c for c in doc.chunks if c.located and c.end > c.start), key=lambda c: (c.start, -c.end))  # type: ignore[operator]
    if not length or not placed:
        return ""
    lanes: list[int] = []
    bars = []
    for chunk in placed:
        lane = next((i for i, end in enumerate(lanes) if end <= chunk.start), None)  # type: ignore[operator]
        if lane is None:
            lane = min(len(lanes), _MAX_LANES - 1)
            if lane == len(lanes):
                lanes.append(0)
        lanes[lane] = max(lanes[lane], chunk.end)  # type: ignore[type-var]
        left = chunk.start / length * 100  # type: ignore[operator]
        width = max((chunk.end - chunk.start) / length * 100, 0.25)  # type: ignore[operator]
        score = f" · score {chunk.score:.3g}" if chunk.score is not None else ""
        bars.append(
            f'<a class="cmb {palette.classes(chunk)}" href="#d{number}:c{chunk.index}" '
            f'style="left:{left:.3f}%;width:{width:.3f}%;top:{lane * _LANE_HEIGHT}px" '
            f'title="#{chunk.index} · {chunk.size}{score}"></a>'
        )
    gap_top = len(lanes) * _LANE_HEIGHT + 2
    for start, end in doc.gaps:
        bars.append(
            f'<span class="cmg" style="left:{start / length * 100:.3f}%;width:{max((end - start) / length * 100, 0.2):.3f}%;top:{gap_top}px" '
            f'title="gap: characters {start}–{end}"></span>'
        )
    height = gap_top + (6 if doc.gaps else 0)
    return f'<div class="cm" style="height:{height}px" aria-label="Chunk map">{"".join(bars)}</div>'


def _compare_pane(report: Report, palette: Palette, number: int, siblings: list[tuple[int, DocumentResult]]) -> str:
    rows = []
    for other_number, other in siblings:
        sizes = sorted(chunk.size for chunk in other.chunks)
        counts = _severity_counts(other.all_issues)
        current = " (this run)" if other_number == number else ""
        stats = (
            f"{len(other.chunks)} chunks · median {_number(_median(sizes)) if sizes else '–'} · max {sizes[-1] if sizes else '–'} {e(report.size_unit)}"
            f" · coverage {f'{other.coverage:.1%}' if other.coverage is not None else '–'}"
            f" · {counts['error']} errors · {counts['warning']} warnings"
        )
        rows.append(
            f'<div class="cmp"><div class="cmp-head"><a href="#d{other_number}"><b>{e(str(other.run))}</b></a>{current}'
            f'<span class="muted">{stats}</span></div>{_chunk_map(palette, other_number, other)}</div>'
        )
    return (
        '<p class="sub">The same document in every run, on the same scale. Click a bar to open that chunk.</p>'
        + "".join(rows)
    )


def _source_pane(palette: Palette, number: int, doc: DocumentResult) -> str:
    text = doc.text or ""
    classes_of = {chunk.index: palette.classes(chunk) for chunk in doc.chunks}
    by_start: dict[int, list[ChunkResult]] = {}
    for chunk in doc.chunks:
        if chunk.located:
            by_start.setdefault(chunk.start, []).append(chunk)  # type: ignore[arg-type]
    partial = {chunk.index for chunk in doc.chunks if chunk.status == "partial"}

    out = []
    for start, end, active in segments(doc):
        for chunk in by_start.pop(start, []):
            out.append(f'<a class="mk" href="#d{number}:c{chunk.index}" title="chunk #{chunk.index}">#{chunk.index}</a>')
        piece = e(text[start:end])
        if not active:
            if piece.strip():
                out.append(f'<span class="gap" title="not in any chunk">{piece}</span>')
            else:
                out.append(piece)
            continue
        classes = ["seg", classes_of[active[0]]]
        if len(active) > 1:  # overlap: drawn in the colours of the first two chunks, top and bottom
            classes.extend(("ov", f"o{active[1] % 4}"))
        if any(index in partial for index in active):
            classes.append("pt")
        label = ", ".join(f"#{index}" for index in active)
        out.append(f'<span class="{" ".join(classes)}" data-c="{" ".join(map(str, active))}" title="chunk {label}">{piece}</span>')

    unplaced = [chunk for chunk in doc.chunks if not chunk.located]
    note = ""
    if unplaced:
        links = ", ".join(f'<a href="#d{number}:chunks:c{c.index}">#{c.index}</a>' for c in unplaced[:50])
        more = f" and {len(unplaced) - 50} more" if len(unplaced) > 50 else ""
        note = f'<p class="note">{len(unplaced)} chunk(s) could not be placed in the source: {links}{more}.</p>'
    legend = (
        '<div class="legend"><span><b class="mk">#n</b> where a chunk starts</span><span><i class="sw ovs"></i>overlap: text in 2+ chunks, dashed (top half: earlier chunk, bottom half: next chunk)</span>'
        '<span><i class="sw gaps"></i>gap: in no chunk</span><span><i class="sw pts"></i>partial match</span>'
        "<span>Click text or a bar to inspect its chunk</span></div>"
    )
    return f'{_chunk_map(palette, number, doc)}{legend}{note}<div class="src" data-doc="{number}">{"".join(out)}</div>'


def _chunks_pane(report: Report, number: int, doc: DocumentResult) -> str:
    if not doc.chunks:
        return '<p class="sub">No chunks.</p>'
    sort = ""
    if any(chunk.score is not None for chunk in doc.chunks):
        sort = '<label>Order <select class="sort-cards"><option value="index">document order</option><option value="rank">retrieval rank</option></select></label>'
    toolbar = (
        f'<div class="toolbar"><label><input type="checkbox" class="only-issues"> Show only chunks with errors or warnings</label>{sort}</div>'
    )
    cards = "".join(_card(report, number, chunk) for chunk in doc.chunks)
    return f'{toolbar}<div class="cards">{cards}</div>'


def _card(report: Report, number: int, chunk: ChunkResult) -> str:
    level = _size_level(chunk.size, report)
    flagged = any(issue.severity != "info" for issue in chunk.issues)
    head = [f'<span class="cid">#{chunk.index}</span>', _status_pill(chunk.status), _pill(f"{chunk.size} {report.size_unit}", level)]
    if chunk.score is not None:
        head.append(f'<span class="pill score" title="retrieval score">rank {chunk.rank} · score {chunk.score:.4g}</span>')
    if report.max_size:
        head.append(_bar(chunk.size, report.max_size, level))
    if chunk.located:
        head.append(f'<span class="muted">chars {chunk.start}–{chunk.end}</span>')
    if chunk.located and chunk.status != "unmatched":
        head.append(f'<a class="goto" href="#d{number}:c{chunk.index}">show in source</a>')
    issues = ""
    if chunk.issues:
        items = "".join(f"<li>{_severity_pill(i.severity)} {e(i.message)}</li>" for i in chunk.issues)
        issues = f'<ul class="issues">{items}</ul>'
    meta = _metadata(chunk)
    return (
        f'<article class="card" id="d{number}-c{chunk.index}" data-flagged="{int(flagged)}" data-index="{chunk.index}" data-rank="{chunk.rank or 0}">'
        f'<div class="head">{"".join(head)}</div>{issues}{meta}<pre>{e(chunk.chunk.text)}</pre></article>'
    )


def _metadata(chunk: ChunkResult) -> str:
    fields: dict[str, Any] = {}
    if chunk.chunk.id is not None:
        fields["id"] = chunk.chunk.id
    if chunk.chunk.parent_id is not None:
        fields["parent_id"] = chunk.chunk.parent_id
    if chunk.chunk.doc_id is not None:
        fields["doc_id"] = chunk.chunk.doc_id
    if chunk.chunk.start is not None:
        fields["offsets (given)"] = f"{chunk.chunk.start}–{chunk.chunk.end if chunk.chunk.end is not None else '?'}"
    fields.update(chunk.chunk.metadata)
    if not fields:
        return ""
    rows = "".join(f"<tr><th>{e(str(key))}</th><td>{e(_short(value))}</td></tr>" for key, value in fields.items())
    return f'<details class="meta"><summary>Metadata ({len(fields)})</summary><table>{rows}</table></details>'


def _issues_pane(number: int, doc: DocumentResult) -> str:
    issues = sorted(doc.all_issues, key=lambda i: (_SEVERITY_ORDER[i.severity], -1 if i.chunk is None else i.chunk))
    if not issues:
        return '<p class="sub">No issues found.</p>'
    rows = []
    for issue in issues:
        where = "document" if issue.chunk is None else f'<a href="#d{number}:chunks:c{issue.chunk}">#{issue.chunk}</a>'
        rows.append(
            f"<tr><td>{_severity_pill(issue.severity)}</td><td>{where}</td><td><code>{e(issue.code)}</code></td>"
            f"<td>{e(issue.message)}</td></tr>"
        )
    return (
        '<div class="scroll"><table class="grid"><thead><tr><th>Severity</th><th>Where</th><th>Check</th>'
        f'<th>Message</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
    )


# ── Small components ──────────────────────────────────────────────────────────


def _tiles(pairs: list[tuple[str, Any]]) -> str:
    return '<div class="tiles">' + "".join(f'<div class="tile"><b>{e(str(v))}</b><span>{e(k)}</span></div>' for k, v in pairs) + "</div>"


def _pill(text: str, level: str = "") -> str:
    return f'<span class="pill {level}">{e(text)}</span>'


def _severity_pill(severity: str) -> str:
    return f'<span class="pill sev-{severity}">{_SEVERITY_LABEL[severity]}</span>'


def _status_pill(status: str) -> str:
    level = {"unmatched": "warn", "partial": "info"}.get(status, "")
    return f'<span class="pill {level}" title="{e(_STATUS_HELP[status])}">{e(status.replace("_", " "))}</span>'


def _bar(size: int, limit: int, level: str) -> str:
    width = min(size / limit, 1) * 100
    return f'<span class="bar" title="{size} of {limit}"><i class="{level}" style="width:{width:.1f}%"></i></span>'


def _size_level(size: int, report: Report) -> str:
    if report.max_size is not None and size > report.max_size:
        return "over"
    if report.min_size is not None and size < report.min_size:
        return "warn"
    return ""


def _severity_counts(issues: list[Issue]) -> dict[str, int]:
    counts = {"error": 0, "warning": 0, "info": 0}
    for issue in issues:
        counts[issue.severity] += 1
    return counts


def _histogram(sizes: list[int], unit: str, limit: int | None) -> str:
    """Single-series histogram as inline SVG; bins over the limit use the 'over' status colour."""
    top = max(max(sizes), limit or 0)
    bins = 24
    width_per_bin = max(1, math.ceil((top + 1) / bins))
    bins = math.ceil((top + 1) / width_per_bin)
    counts = [0] * bins
    for size in sizes:
        counts[min(size // width_per_bin, bins - 1)] += 1
    peak = max(counts)

    w, h, left, bottom, top_pad = 720, 200, 40, 28, 26
    plot_w, plot_h = w - left - 12, h - bottom - top_pad
    step = plot_w / bins
    bars = []
    for number, count in enumerate(counts):
        if not count:
            continue
        low, high = number * width_per_bin, (number + 1) * width_per_bin - 1
        bar_h = max(2.0, count / peak * plot_h)
        x, y = left + number * step + 1, top_pad + plot_h - bar_h
        bw = max(1.0, step - 2)
        r = min(4.0, bw / 2, bar_h)
        over = limit is not None and low > limit
        path = f"M{x:.1f},{y + bar_h:.1f}V{y + r:.1f}Q{x:.1f},{y:.1f} {x + r:.1f},{y:.1f}H{x + bw - r:.1f}Q{x + bw:.1f},{y:.1f} {x + bw:.1f},{y + r:.1f}V{y + bar_h:.1f}Z"
        label = f"{low}–{high} {unit}: {count} chunk{'s' if count != 1 else ''}" + (" (over the limit)" if over else "")
        bars.append(f'<path class="hb{" over" if over else ""}" d="{path}"><title>{e(label)}</title></path>')

    axis_y = top_pad + plot_h
    parts = [
        f'<svg class="hist" viewBox="0 0 {w} {h}" role="img" aria-label="Histogram of chunk sizes in {e(unit)}">',
        f'<line class="axis" x1="{left}" y1="{axis_y}" x2="{w - 12}" y2="{axis_y}"/>',
        f'<text class="tick" x="{left - 6}" y="{top_pad + 4}" text-anchor="end">{peak}</text>',
        f'<text class="tick" x="{left - 6}" y="{axis_y}" text-anchor="end">0</text>',
        f'<text class="tick" x="{left}" y="{h - 8}">0</text>',
        f'<text class="tick" x="{w - 12}" y="{h - 8}" text-anchor="end">{bins * width_per_bin} {e(unit)}</text>',
        *bars,
    ]
    if limit is not None:
        lx = left + (limit + 1) / width_per_bin * step
        parts.append(f'<line class="limit" x1="{lx:.1f}" y1="{top_pad}" x2="{lx:.1f}" y2="{axis_y}"/>')
        parts.append(f'<text class="tick" x="{lx:.1f}" y="{top_pad - 10}" text-anchor="middle">limit {limit}</text>')
    parts.append("</svg>")
    legend = ""
    if limit is not None:
        legend = '<div class="legend"><span><i class="sw hbs"></i>chunks per size range</span><span><i class="sw overs"></i>✕ over the limit</span></div>'
    return legend + "".join(parts)


def _median(values: list[int]) -> float:
    if not values:
        return 0
    middle = len(values) // 2
    return values[middle] if len(values) % 2 else (values[middle - 1] + values[middle]) / 2


def _number(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else f"{value:.1f}"


def _short(value: Any) -> str:
    if isinstance(value, str):
        text = value
    else:
        try:
            text = json.dumps(value, ensure_ascii=False, default=str)
        except (TypeError, ValueError):
            text = repr(value)
    return text if len(text) <= _METADATA_VALUE_LIMIT else text[:_METADATA_VALUE_LIMIT] + "…"


# ── Assets ────────────────────────────────────────────────────────────────────

CSS = """
:root{--bg:#fbfaf7;--panel:#fff;--ink:#1f2328;--muted:#5f6670;--line:#e4e1da;--accent:#2f6fde;--code:#f2f0eb;
--over:#c4372d;--warn:#a86a00;--info:#2f6fde;
--k0:rgba(47,111,222,.13);--k0b:#2f6fde;--k1:rgba(30,150,90,.14);--k1b:#1e965a;--k2:rgba(132,84,214,.13);--k2b:#8454d6;--k3:rgba(0,150,170,.14);--k3b:#0096aa;
--k0s:rgba(47,111,222,.42);--k1s:rgba(30,150,90,.42);--k2s:rgba(132,84,214,.42);--k3s:rgba(0,150,170,.42);--ovl:#1f2328;
--gap:rgba(196,55,45,.12);--sel:rgba(255,196,0,.45);color-scheme:light dark}
:root[data-theme="light"]{color-scheme:light}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#15171b;--panel:#1c1f24;--ink:#e7e7e7;--muted:#a1a8b2;--line:#2d3139;--accent:#7aa7ff;--code:#24272d;
--over:#ff7a6e;--warn:#e7b04a;--info:#7aa7ff;
--k0:rgba(122,167,255,.17);--k0b:#7aa7ff;--k1:rgba(90,200,140,.16);--k1b:#5ac88c;--k2:rgba(180,140,255,.17);--k2b:#b48cff;--k3:rgba(60,200,220,.16);--k3b:#3cc8dc;
--k0s:rgba(122,167,255,.62);--k1s:rgba(90,200,140,.58);--k2s:rgba(180,140,255,.62);--k3s:rgba(60,200,220,.58);--ovl:#f2f2f2;
--gap:rgba(255,122,110,.16);--sel:rgba(255,200,40,.35)}}
:root[data-theme="dark"]{color-scheme:dark;--bg:#15171b;--panel:#1c1f24;--ink:#e7e7e7;--muted:#a1a8b2;--line:#2d3139;--accent:#7aa7ff;--code:#24272d;
--over:#ff7a6e;--warn:#e7b04a;--info:#7aa7ff;
--k0:rgba(122,167,255,.17);--k0b:#7aa7ff;--k1:rgba(90,200,140,.16);--k1b:#5ac88c;--k2:rgba(180,140,255,.17);--k2b:#b48cff;--k3:rgba(60,200,220,.16);--k3b:#3cc8dc;
--k0s:rgba(122,167,255,.62);--k1s:rgba(90,200,140,.58);--k2s:rgba(180,140,255,.62);--k3s:rgba(60,200,220,.58);--ovl:#f2f2f2;
--gap:rgba(255,122,110,.16);--sel:rgba(255,200,40,.35)}
*{box-sizing:border-box}body{margin:0;font:14px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;background:var(--bg);color:var(--ink)}
a{color:var(--accent);text-decoration:none}a:hover{text-decoration:underline}
code{font:12px ui-monospace,SFMono-Regular,Menlo,monospace}
.layout{display:grid;grid-template-columns:280px minmax(0,1fr);min-height:100vh}
nav{border-right:1px solid var(--line);padding:16px 0;position:sticky;top:0;height:100vh;overflow:auto;background:var(--panel)}
nav .brand{padding:0 16px 12px;font-weight:650}nav .brand small{display:block;color:var(--muted);font-weight:400;font-size:12px}
nav a.file{display:flex;gap:8px;padding:5px 16px;color:var(--ink);font-size:13px;align-items:baseline}
nav a.file:hover,nav a.file.active{background:var(--k0);text-decoration:none}
nav .name{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
nav .count{margin-left:auto;color:var(--muted);font-size:12px;font-variant-numeric:tabular-nums}
nav .flag{color:var(--warn);font-size:11px;white-space:nowrap}
nav .group{padding:14px 16px 4px;color:var(--muted);font-size:11px;text-transform:uppercase;letter-spacing:.06em}
main{padding:24px 32px 80px;max-width:1240px}
h1{font-size:22px;margin:0 0 4px;word-break:break-word}h2{font-size:15px;margin:28px 0 10px}.sub{color:var(--muted);margin-bottom:12px}
.tiles{display:flex;flex-wrap:wrap;gap:10px;margin:12px 0 18px}
.tile{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:8px 12px;min-width:112px}
.tile b{display:block;font-size:18px;font-variant-numeric:tabular-nums}.tile span{color:var(--muted);font-size:12px}
.tabs{display:flex;gap:4px;border-bottom:1px solid var(--line);margin-bottom:14px}
.tabs a{padding:8px 14px;color:var(--muted);border-bottom:2px solid transparent;margin-bottom:-1px}
.tabs a.active{color:var(--ink);border-color:var(--accent);font-weight:600}.tabs a:hover{text-decoration:none;color:var(--ink)}
.scroll{overflow-x:auto}
table.grid{border-collapse:collapse;width:100%;background:var(--panel);border:1px solid var(--line);border-radius:8px}
table.grid th,table.grid td{padding:6px 10px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
table.grid th{font-size:12px;color:var(--muted);font-weight:600}.num{text-align:right!important;font-variant-numeric:tabular-nums}
.pill{display:inline-block;font:11px/1.6 -apple-system,sans-serif;padding:0 7px;border-radius:10px;background:var(--code);border:1px solid var(--line);white-space:nowrap}
.pill.over,.pill.sev-error{color:var(--over);border-color:var(--over)}.pill.warn,.pill.sev-warning{color:var(--warn);border-color:var(--warn)}
.pill.info,.pill.sev-info{color:var(--info);border-color:var(--info)}
.muted{color:var(--muted);font-size:12px}
.bar{display:inline-block;position:relative;height:6px;width:120px;background:var(--code);border-radius:3px;overflow:hidden}
.bar i{position:absolute;inset:0 auto 0 0;background:var(--muted)}.bar i.over{background:var(--over)}.bar i.warn{background:var(--warn)}
.legend{display:flex;flex-wrap:wrap;gap:6px 16px;color:var(--muted);font-size:12px;margin:0 0 10px}
.sw{display:inline-block;width:12px;height:12px;border-radius:2px;margin-right:4px;vertical-align:-2px}
.sw.k0{background:var(--k0);box-shadow:inset 0 -2px var(--k0b)}.sw.k1{background:var(--k1);box-shadow:inset 0 -2px var(--k1b)}
.sw.ovs{background:linear-gradient(var(--k0s) 0 50%,var(--k1s) 50% 100%);outline:1px dashed var(--ovl);outline-offset:-1px}
.sw.gaps{background:var(--gap);box-shadow:inset 0 -2px var(--over)}.sw.pts{box-shadow:inset 0 -2px var(--muted);background:var(--code)}
.sw.hbs{background:var(--muted)}.sw.overs{background:var(--over)}
.note{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:8px 12px;font-size:13px}
.src{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:14px 16px;white-space:pre-wrap;word-break:break-word;
font:12.5px/1.65 ui-monospace,SFMono-Regular,Menlo,monospace}
.seg{cursor:pointer;border-radius:2px}
.seg.ov{outline:1px dashed var(--ovl);outline-offset:1px;color:var(--ink)}
.seg.pt{box-shadow:inset 0 -2px var(--muted)}
.seg.sel{background:var(--sel)!important;color:var(--ink)!important;box-shadow:inset 0 -2px var(--warn)}
.gap{background:var(--gap);box-shadow:inset 0 -2px var(--over)}
.mk{font:10px/1.4 -apple-system,sans-serif;padding:0 4px;margin:0 2px;border-radius:6px;background:var(--ink);color:var(--bg);vertical-align:1px;white-space:nowrap}
a.mk:hover{text-decoration:none;opacity:.8}b.mk{font-weight:400}
.toolbar{display:block;margin:0 0 12px;color:var(--muted);font-size:13px}
.cards.only-flagged .card[data-flagged="0"]{display:none}
.card{background:var(--panel);border:1px solid var(--line);border-radius:10px;margin:0 0 12px;overflow:hidden;scroll-margin-top:16px}
.card.hl{outline:2px solid var(--accent)}
.card .head{padding:8px 12px;border-bottom:1px solid var(--line);display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.card .cid{font-weight:650;font-variant-numeric:tabular-nums}.card .goto{margin-left:auto;font-size:12px}
.card pre{margin:0;padding:10px 12px;white-space:pre-wrap;word-break:break-word;font:12.5px/1.55 ui-monospace,SFMono-Regular,Menlo,monospace;max-height:520px;overflow:auto}
.card ul.issues{margin:0;padding:8px 12px 8px 30px;border-bottom:1px solid var(--line);font-size:13px}.card ul.issues li{margin:2px 0}
details.meta{border-bottom:1px solid var(--line);font-size:12px}details.meta summary{cursor:pointer;padding:6px 12px;color:var(--muted)}
details.meta table{border-collapse:collapse;margin:0 12px 8px}details.meta th{text-align:left;color:var(--muted);font-weight:600;padding:2px 12px 2px 0;vertical-align:top;white-space:nowrap}
details.meta td{font-family:ui-monospace,Menlo,monospace;word-break:break-all;padding:2px 0}
svg.hist{width:100%;max-width:720px;height:auto;display:block}
svg.hist .hb{fill:var(--muted);opacity:.75}svg.hist .hb.over{fill:var(--over);opacity:.9}svg.hist .hb:hover{opacity:1}
svg.hist .axis{stroke:var(--line)}svg.hist .limit{stroke:var(--ink);stroke-dasharray:4 3;opacity:.6}
svg.hist .tick{fill:var(--muted);font-size:11px}
#drawer{position:fixed;right:16px;bottom:16px;width:min(560px,calc(100vw - 32px));max-height:60vh;overflow:auto;background:var(--panel);
border:1px solid var(--line);border-radius:12px;box-shadow:0 10px 30px rgba(0,0,0,.18);z-index:10}
#drawer .close{position:sticky;top:0;float:right;margin:6px 8px;border:0;background:transparent;color:var(--muted);font-size:20px;cursor:pointer}
#drawer .card{margin:0;border:0}
.sw.k0{background:var(--k0b)}.sw.k1{background:var(--k1b)}.sw.k2{background:var(--k2b)}.sw.k3{background:var(--k3b)}
.sw.sw-line{background:transparent;box-shadow:inset 0 -2px var(--line);border:1px solid var(--line)}
nav .theme{display:block;margin-top:8px;border:1px solid var(--line);background:var(--bg);color:var(--muted);border-radius:6px;padding:2px 8px;font-size:11px;cursor:pointer}
nav .theme:hover{color:var(--ink)}
.colorbar{display:flex;flex-wrap:wrap;align-items:center;gap:8px 16px;margin:0 0 12px;font-size:12px;color:var(--muted)}
.colorbar select,.toolbar select{font:inherit;font-size:12px;color:var(--ink);background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:2px 6px;margin-left:4px}
.colorbar .legends{display:flex;flex-wrap:wrap;gap:6px}.lg{display:none;flex-wrap:wrap;align-items:center;gap:4px 10px}.lg .sw{margin:0 2px}
.lgi{white-space:nowrap}.lgi small{color:var(--muted)}
.toolbar{display:flex;flex-wrap:wrap;gap:8px 20px;margin:0 0 12px;color:var(--muted);font-size:13px}
.cm{position:relative;margin:0 0 12px;background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:0;box-sizing:content-box;border-width:8px 10px;border-color:var(--panel);outline:1px solid var(--line)}
.cmb{position:absolute;height:8px;border-radius:2px;background:var(--muted);opacity:.9;box-shadow:0 0 0 1px var(--panel)}
.cmb:hover{opacity:1;outline:2px solid var(--ink);z-index:2}
.cmg{position:absolute;height:4px;border-radius:2px;background:var(--over)}
.cmp{margin:0 0 18px}.cmp-head{display:flex;flex-wrap:wrap;gap:4px 12px;align-items:baseline;margin:0 0 6px;font-size:13px}
.pill.score{color:var(--ink);border-color:#f47230}
.query{font-size:14px}.query q{font-weight:600}
td.preview{color:var(--muted);font-size:12.5px}
@media (max-width:820px){.layout{grid-template-columns:1fr}nav{position:static;height:auto}main{padding:16px}}
"""

JS = """
(function(){
var drawer=document.getElementById('drawer'),body=drawer.querySelector('.body');
function parse(){var p=decodeURIComponent(location.hash.slice(1)||'overview').split(':');
  var r={view:p[0],tab:null,chunk:null};p.slice(1).forEach(function(x){if(/^c\\d+$/.test(x))r.chunk=+x.slice(1);else r.tab=x;});return r;}
function route(){var r=parse(),view=document.getElementById('v-'+r.view);
  if(!view){r={view:'overview',tab:null,chunk:null};view=document.getElementById('v-overview');}
  document.querySelectorAll('.view').forEach(function(v){v.hidden=v!==view;});
  document.querySelectorAll('nav a.file').forEach(function(a){a.classList.toggle('active',a.dataset.view===r.view);});
  closeDrawer();
  if(r.view==='overview'){window.scrollTo(0,0);return;}
  var tab=r.tab||view.dataset['default'];
  if(!view.querySelector('.pane[data-tab="'+tab+'"]'))tab=view.dataset['default'];
  view.querySelectorAll('.pane').forEach(function(p){p.hidden=p.dataset.tab!==tab;});
  view.querySelectorAll('.tabs a').forEach(function(a){a.classList.toggle('active',a.dataset.tab===tab);});
  if(r.chunk===null){window.scrollTo(0,0);return;}
  if(tab==='source')select(view,r.chunk,true);
  else{var card=document.getElementById(r.view+'-c'+r.chunk);if(card){card.classList.add('hl');card.scrollIntoView({block:'start'});
    setTimeout(function(){card.classList.remove('hl');},1600);}}
}
function select(view,index,scroll){
  view.querySelectorAll('.seg.sel').forEach(function(s){s.classList.remove('sel');});
  var segs=view.querySelectorAll('.seg[data-c~="'+index+'"]');
  segs.forEach(function(s){s.classList.add('sel');});
  view.dataset.selected=index;
  if(scroll&&segs.length)segs[0].scrollIntoView({block:'center'});
  var card=document.getElementById(view.id.slice(2)+'-c'+index);
  if(card){var copy=card.cloneNode(true);copy.removeAttribute('id');body.innerHTML='';body.appendChild(copy);drawer.hidden=false;}
}
function closeDrawer(){drawer.hidden=true;body.innerHTML='';}
document.addEventListener('click',function(ev){
  var seg=ev.target.closest('.seg');
  if(seg){var view=seg.closest('.view'),list=seg.dataset.c.split(' ').map(Number),cur=+view.dataset.selected;
    var i=list.indexOf(cur),next=list[(i+1)%list.length];
    try{history.replaceState(null,'','#'+view.id.slice(2)+':c'+next);}catch(e){}select(view,next,false);return;}
  if(ev.target.closest('#drawer .close'))closeDrawer();
});
function setColor(mode){document.body.dataset.color=mode;document.querySelectorAll('.color-select').forEach(function(s){s.value=mode;});}
setColor(document.body.dataset.color);
var themes=['auto','light','dark'],themeButton=document.querySelector('nav .theme');
function setTheme(t){if(t==='auto')document.documentElement.removeAttribute('data-theme');else document.documentElement.dataset.theme=t;
  if(themeButton)themeButton.textContent='Theme: '+t;}
setTheme(document.documentElement.dataset.theme||'auto');
if(themeButton)themeButton.addEventListener('click',function(){var t=document.documentElement.dataset.theme||'auto';setTheme(themes[(themes.indexOf(t)+1)%3]);});
document.addEventListener('change',function(ev){
  var t=ev.target;
  if(t.classList.contains('only-issues')){t.closest('.pane').querySelector('.cards').classList.toggle('only-flagged',t.checked);}
  if(t.classList.contains('color-select'))setColor(t.value);
  if(t.classList.contains('sort-cards')){var box=t.closest('.pane').querySelector('.cards'),cards=Array.prototype.slice.call(box.children);
    cards.sort(function(a,b){if(t.value==='rank'){var ra=+a.dataset.rank||1e9,rb=+b.dataset.rank||1e9;return ra-rb;}return a.dataset.index-b.dataset.index;});
    cards.forEach(function(c){box.appendChild(c);});}
});
document.addEventListener('keydown',function(ev){if(ev.key==='Escape')closeDrawer();});
window.addEventListener('hashchange',route);route();
})();
"""
