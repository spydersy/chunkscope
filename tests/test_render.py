import re

import chunkscope
from chunkscope.render import render_html

from conftest import fixed_size


def test_report_is_self_contained_and_offline(guide):
    page = render_html(chunkscope.analyze(fixed_size(guide, 300, 50), source=guide, max_tokens=250))
    assert "Content-Security-Policy" in page and "default-src 'none'" in page
    assert not re.search(r'(src|href)="(https?:)?//', page)  # no external resources
    assert page.count('class="card"') == len(fixed_size(guide, 300, 50))
    assert '<svg class="hist"' in page


def test_chunk_text_is_escaped():
    evil = '<script>alert("x")</script>'
    page = render_html(chunkscope.analyze([evil, {"text": "ok", "metadata": {"<b>": "<i>"}}], source=evil + "ok"))
    assert evil not in page
    assert "&lt;script&gt;" in page
    assert "<th>&lt;b&gt;</th><td>&lt;i&gt;</td>" in page


def test_without_source_there_is_no_source_tab():
    page = render_html(chunkscope.analyze(["a", "b"]))
    assert 'data-tab="source"' not in page
    assert 'data-default="chunks"' in page


def test_report_writes_file(tmp_path, guide):
    out = tmp_path / "sub" / "r.html"
    result = chunkscope.report(fixed_size(guide, 500), source=guide, output=out, title="Guide")
    assert out.read_text(encoding="utf-8").startswith("<!doctype html>")
    assert result.title == "Guide"


def test_notebook_repr_is_an_isolated_iframe():
    html = chunkscope.analyze(["a"], source="a")._repr_html_()
    assert html.startswith("<iframe srcdoc=") and 'sandbox="allow-scripts"' in html
