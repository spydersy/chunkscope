"""Colourings for the source view and the chunk map.

Every chunk carries one CSS class per colouring (``k1 z3 v2 r4 m0x2``), and
the page switches between them by changing ``body[data-color]``. Nothing is
recomputed in the browser, so switching is instant and works offline.

Colour rules (from a validated palette):
- chunk: four alternating hues, only to tell neighbours apart;
- size and score: one hue each, light to dark (blue for size, orange for score);
- issues: the status colours, always paired with an icon and a label;
- metadata: eight categorical hues in fixed order; further values fold into "other".
"""

from __future__ import annotations

import html
from collections import Counter

from .analyze import meta_value
from .models import ChunkResult, Report

e = html.escape

CATEGORICAL = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647")
OTHER = "#9a9a9a"
BLUE_SOLID = ("#b6d5f8", "#84b9f3", "#519ced", "#257de0", "#1757ac")
ORANGE_SOLID = ("#fcd3bd", "#f9ae86", "#f68b54", "#f47230", "#b9501b")
SEQ_ALPHA = (0.08, 0.16, 0.26, 0.38, 0.52)
CRITICAL, WARNING, INFO = "#dc3c3d", "#fbb315", "#8a94a6"
STEPS = 5
_LABEL_LIMIT = 48


def _rgba(hex_color: str, alpha: float) -> str:
    red, green, blue = (int(hex_color[i : i + 2], 16) for i in (1, 3, 5))
    return f"rgba({red},{green},{blue},{alpha})"


def _bucket(value: float, low: float, high: float) -> int:
    if high <= low:
        return STEPS - 1
    return max(0, min(STEPS - 1, int((value - low) / (high - low) * STEPS)))


class Palette:
    def __init__(self, report: Report) -> None:
        self.report = report
        chunks = report.chunks
        sizes = [c.size for c in chunks]
        self.size_top = report.max_size or (max(sizes) if sizes else 0)
        scores = [c.score for c in chunks if c.score is not None]
        self.score_range = (min(scores), max(scores)) if scores else None
        self.keys = list(report.color_metadata)
        self.categories: list[dict[str, int]] = []
        self.counts: list[Counter[str]] = []
        for key in self.keys:
            counter: Counter[str] = Counter()
            for chunk in chunks:
                value = meta_value(chunk.chunk.metadata.get(key))
                if value is not None:
                    counter[value] += 1
            # The most frequent values get a hue (at most eight), in order of first appearance.
            kept = {value for value, _ in counter.most_common(len(CATEGORICAL))}
            ordered = [value for value in counter if value in kept]  # Counter keeps insertion order
            self.categories.append({value: index for index, value in enumerate(ordered)})
            self.counts.append(counter)

    # ── Per chunk ──────────────────────────────────────────────────────────

    def classes(self, chunk: ChunkResult) -> str:
        names = [f"k{chunk.index % 4}"]
        if self.report.max_size is not None and chunk.size > self.report.max_size:
            names.append("zx")
        else:
            names.append(f"z{_bucket(chunk.size, 0, self.size_top)}")
        severities = {issue.severity for issue in chunk.issues}
        names.append("v3" if "error" in severities else "v2" if "warning" in severities else "v1" if severities else "v0")
        if chunk.score is None or self.score_range is None:
            names.append("rn")
        else:
            names.append(f"r{_bucket(chunk.score, *self.score_range)}")
        for number, key in enumerate(self.keys):
            value = meta_value(chunk.chunk.metadata.get(key))
            if value is None:
                names.append(f"m{number}n")
            else:
                names.append(f"m{number}x{self.categories[number].get(value, len(CATEGORICAL))}")
        return " ".join(names)

    # ── Modes and legends ──────────────────────────────────────────────────

    def modes(self) -> list[tuple[str, str]]:
        modes = [("chunk", "Chunk"), ("size", f"Size ({self.report.size_unit})"), ("issues", "Issues")]
        if self.score_range is not None:
            modes.append(("score", "Retrieval score"))
        modes.extend((f"m{number}", f"Metadata: {key}") for number, key in enumerate(self.keys))
        return modes

    def initial(self) -> str:
        wanted = self.report.color_by
        if wanted.startswith("meta:") and wanted[5:] in self.keys:
            return f"m{self.keys.index(wanted[5:])}"
        if wanted == "score" and self.score_range is None:
            return "chunk"
        return wanted if wanted in ("chunk", "size", "issues", "score") else "chunk"

    def legends(self) -> str:
        unit = self.report.size_unit
        parts = [
            '<span class="lg lg-chunk"><i class="sw k0"></i><i class="sw k1"></i><i class="sw k2"></i><i class="sw k3"></i>'
            "alternating colours tell neighbouring chunks apart</span>"
        ]
        steps = "".join(f'<i class="sw" style="background:{color}"></i>' for color in BLUE_SOLID)
        limit = self.report.max_size
        over = f'<i class="sw" style="background:{CRITICAL}"></i>✕ over {limit}' if limit else ""
        parts.append(f'<span class="lg lg-size">0 {steps} {self.size_top} {e(unit)} {over}</span>')
        parts.append(
            '<span class="lg lg-issues"><i class="sw sw-line"></i>no issues'
            f'<i class="sw" style="background:{INFO}"></i>ℹ info'
            f'<i class="sw" style="background:{WARNING}"></i>▲ warning'
            f'<i class="sw" style="background:{CRITICAL}"></i>✕ error</span>'
        )
        if self.score_range is not None:
            low, high = self.score_range
            steps = "".join(f'<i class="sw" style="background:{color}"></i>' for color in ORANGE_SOLID)
            parts.append(f'<span class="lg lg-score">{low:.3g} {steps} {high:.3g} · <i class="sw sw-line"></i>not scored</span>')
        for number, key in enumerate(self.keys):
            items = []
            for value, index in self.categories[number].items():
                label = value if len(value) <= _LABEL_LIMIT else value[: _LABEL_LIMIT - 1] + "…"
                items.append(f'<span class="lgi"><i class="sw" style="background:{CATEGORICAL[index]}"></i>{e(label)} <small>{self.counts[number][value]}</small></span>')
            rest = len(self.counts[number]) - len(self.categories[number])
            if rest > 0:
                items.append(f'<span class="lgi"><i class="sw" style="background:{OTHER}"></i>{rest} other value{"s" if rest != 1 else ""}</span>')
            items.append('<span class="lgi"><i class="sw sw-line"></i>missing</span>')
            parts.append(f'<span class="lg lg-m{number}">{"".join(items)}</span>')
        return "".join(parts)

    # ── CSS ────────────────────────────────────────────────────────────────

    def css(self) -> str:
        rules: list[str] = []

        def rule(mode: str, cls: str, color: str | None, tint: str | None = None) -> None:
            sel = f'body[data-color="{mode}"]'
            if color is None:  # "no value": faint underline only
                rules.append(f"{sel} .seg.{cls}{{background-color:transparent;box-shadow:inset 0 -1px var(--line)}}")
                rules.append(f"{sel} .cmb.{cls}{{background:var(--line)}}")
                return
            rules.append(f"{sel} .seg.{cls}{{background-color:{tint or _rgba(color, .2)};box-shadow:inset 0 -2px {color}}}")
            rules.append(f"{sel} .cmb.{cls}{{background:{color}}}")

        for index in range(4):
            rules.append(f'body[data-color="chunk"] .seg.k{index}{{background-color:var(--k{index});box-shadow:inset 0 -2px var(--k{index}b)}}')
            rules.append(f'body[data-color="chunk"] .cmb.k{index}{{background:var(--k{index}b)}}')
        # Overlaps in chunk mode: both chunks' colours, stronger than a normal tint,
        # as two bands with each chunk's underline above and below.
        for first in range(4):
            for second in range(4):
                rules.append(
                    f'body[data-color="chunk"] .seg.ov.k{first}.o{second}{{background-color:transparent;'
                    f"background-image:linear-gradient(to bottom,var(--k{first}s) 0 50%,var(--k{second}s) 50% 100%);"
                    f"box-shadow:inset 0 3px var(--k{first}b),inset 0 -3px var(--k{second}b)}}"
                )
        for step in range(STEPS):
            rule("size", f"z{step}", BLUE_SOLID[step], _rgba("#257de0", SEQ_ALPHA[step]))
            rule("score", f"r{step}", ORANGE_SOLID[step], _rgba("#f47230", SEQ_ALPHA[step]))
        rule("size", "zx", CRITICAL, _rgba(CRITICAL, .3))
        rule("score", "rn", None)
        rules.append('body[data-color="score"] .seg.rn{color:var(--muted)}')
        rule("issues", "v0", None)
        rule("issues", "v1", INFO, _rgba(INFO, .25))
        rule("issues", "v2", WARNING, _rgba(WARNING, .32))
        rule("issues", "v3", CRITICAL, _rgba(CRITICAL, .28))
        for number in range(len(self.keys)):
            for index, color in enumerate((*CATEGORICAL, OTHER)):
                rule(f"m{number}", f"m{number}x{index}", color, _rgba(color, .2))
            rule(f"m{number}", f"m{number}n", None)
        modes = [mode for mode, _ in self.modes()]
        rules.extend(f'body[data-color="{mode}"] .lg-{mode}{{display:flex}}' for mode in modes)
        return "".join(rules)
