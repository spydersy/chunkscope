"""One-call entry points."""

from __future__ import annotations

import webbrowser
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from .analyze import analyze
from .models import Report
from .render import render_html

DEFAULT_OUTPUT = "chunkscope-report.html"


def save(result: Report, output: str | Path = DEFAULT_OUTPUT, open_browser: bool = False) -> Path:
    """Write a report to an HTML file and return its path."""
    path = Path(output).expanduser()
    if path.parent and not path.parent.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_html(result), encoding="utf-8")
    if open_browser:
        webbrowser.open(path.resolve().as_uri())
    return path


def report(
    chunks: Iterable[Any],
    source: Any = None,
    *,
    output: str | Path = DEFAULT_OUTPUT,
    open_browser: bool = False,
    **options: Any,
) -> Report:
    """Analyze chunks, write the HTML report, and return the ``Report``.

    Takes the same arguments as ``chunkscope.analyze`` (``sources``,
    ``framework``, ``token_counter``, ``max_tokens``, ``min_tokens``, ``title``)
    plus ``output`` (file path) and ``open_browser``.
    """
    result = analyze(chunks, source, **options)
    save(result, output, open_browser)
    return result
