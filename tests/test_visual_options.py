import json
from dataclasses import dataclass

import pytest

import chunkscope
from chunkscope.cli import main
from chunkscope.colors import CATEGORICAL, Palette
from chunkscope.render import render_html

from conftest import FIXTURES, fixed_size

TEXT = "Alpha one.\nBeta two.\nGamma three.\nDelta four.\n"
CHUNKS = ["Alpha one.", "Beta two.", "Gamma three.", "Delta four."]


# ── Retrieval scores ─────────────────────────────────────────────────────────


def test_scores_list_sets_scores_and_ranks():
    result = chunkscope.analyze(CHUNKS, source=TEXT, scores=[0.1, 0.9, None, 0.5], query="beta?")
    assert [c.score for c in result.chunks] == [0.1, 0.9, None, 0.5]
    assert [c.rank for c in result.chunks] == [3, 1, None, 2]
    assert result.color_by == "score"  # default colouring when scores exist


def test_scores_mapping_by_position_and_id():
    chunks = [{"text": t, "id": f"c{i}"} for i, t in enumerate(CHUNKS)]
    result = chunkscope.analyze(chunks, source=TEXT, scores={0: 0.2, "c3": 0.7})
    assert [c.score for c in result.chunks] == [0.2, None, None, 0.7]


def test_scores_errors_are_clear():
    with pytest.raises(ValueError, match="4 chunks"):
        chunkscope.analyze(CHUNKS, source=TEXT, scores=[0.1])
    with pytest.raises(ValueError, match="no chunk has the id"):
        chunkscope.analyze(CHUNKS, source=TEXT, scores={"missing": 1.0})


def test_scored_inputs_from_frameworks():
    @dataclass
    class Node:
        text: str
        start_char_idx: int | None = None
        end_char_idx: int | None = None
        node_id: str = "n"
        metadata: dict | None = None

        def get_content(self):
            return self.text

    @dataclass
    class NodeWithScore:
        node: Node
        score: float

    pairs = [("Alpha one.", 0.3), ("Beta two.", 0.8)]  # LangChain similarity_search_with_score shape
    assert [c.score for c in chunkscope.analyze(pairs, source=TEXT).chunks] == [0.3, 0.8]
    nodes = [NodeWithScore(Node("Gamma three."), 0.6)]
    assert chunkscope.analyze(nodes, source=TEXT).chunks[0].score == 0.6
    assert chunkscope.analyze([{"text": "Delta four.", "score": 0.4}], source=TEXT).chunks[0].score == 0.4


def test_retrieval_panel_and_rank_ordering_in_report():
    page = render_html(chunkscope.analyze(CHUNKS, source=TEXT, scores=[0.1, 0.9, 0.2, 0.5], query="<b>q</b>"))
    assert "<h2>Retrieval</h2>" in page and "&lt;b&gt;q&lt;/b&gt;" in page
    assert 'class="sort-cards"' in page and 'data-rank="1"' in page
    assert '<body data-color="score">' in page


# ── Colourings ───────────────────────────────────────────────────────────────


def test_metadata_keys_are_picked_automatically():
    chunks = [
        {"text": t, "metadata": {"section": s, "uid": f"u{i}", "const": "x"}}
        for i, (t, s) in enumerate(zip(CHUNKS * 3, ["intro", "body", "body", "end"] * 3))
    ]
    result = chunkscope.analyze(chunks, source=TEXT * 3)
    assert result.color_metadata == ["section"]  # uid is unique per chunk, const never varies


def test_color_by_metadata_key_and_validation():
    chunks = [{"text": t, "metadata": {"part": i % 2}} for i, t in enumerate(CHUNKS)]
    result = chunkscope.analyze(chunks, source=TEXT, color_by="meta:part")
    assert result.color_by == "meta:part" and "part" in result.color_metadata
    assert Palette(result).initial() == "m0"
    with pytest.raises(ValueError, match="color_by"):
        chunkscope.analyze(CHUNKS, source=TEXT, color_by="rainbow")
    with pytest.raises(ValueError, match="theme"):
        chunkscope.analyze(CHUNKS, source=TEXT, theme="neon")


def test_palette_classes_cover_every_colouring():
    chunks = [{"text": "A" * 50, "metadata": {"kind": "x"}}, {"text": "B" * 5, "metadata": {"kind": "y"}}]
    result = chunkscope.analyze(chunks, source="A" * 50 + "B" * 5, max_tokens=20, scores=[0.1, 0.9])
    palette = Palette(result)
    first, second = (palette.classes(c).split() for c in result.chunks)
    assert "zx" in first and "v3" in first  # over the limit: error
    assert "r0" in first and "r4" in second
    assert "m0x0" in first and "m0x1" in second
    css = palette.css()
    assert f'body[data-color="m0"] .cmb.m0x0{{background:{CATEGORICAL[0]}}}' in css


def test_more_than_eight_categories_fold_into_other():
    chunks = [{"text": f"w{i}", "metadata": {"group": f"g{i % 10}"}} for i in range(20)]
    result = chunkscope.analyze(chunks, color_metadata="group")
    palette = Palette(result)
    assert any("m0x8" in palette.classes(c) for c in result.chunks)
    assert "2 other values" in palette.legends()


def test_colour_select_legends_and_theme_in_page(guide):
    page = render_html(chunkscope.analyze(fixed_size(guide, 300, 40), source=guide, theme="dark"))
    assert '<html lang="en" data-theme="dark">' in page
    for mode in ("chunk", "size", "issues"):
        assert f'<option value="{mode}">' in page and f'class="lg lg-{mode}"' in page
    assert 'value="score"' not in page  # no scores, no score colouring


# ── Chunk map ────────────────────────────────────────────────────────────────


def test_chunk_map_has_one_bar_per_placed_chunk_and_marks_gaps(guide):
    chunks = fixed_size(guide, 300, 40)
    del chunks[2]
    page = render_html(chunkscope.analyze(chunks, source=guide))
    assert page.count('class="cmb ') == len(chunks)
    assert 'class="cmg"' in page


# ── Compare ──────────────────────────────────────────────────────────────────


def test_compare_runs(guide):
    result = chunkscope.compare(
        {"small": fixed_size(guide, 200), "large": fixed_size(guide, 600, 60)},
        source=guide,
        max_tokens=400,
    )
    assert result.runs == ["small", "large"]
    assert [d.run for d in result.documents] == ["small", "large"]
    page = render_html(result)
    assert "<h2>Runs</h2>" in page
    assert page.count('data-tab="compare"') == 4  # tab link + pane, in both runs
    assert "Run: small" in page


def test_compare_needs_runs():
    with pytest.raises(ValueError):
        chunkscope.compare({}, source="x")


def test_cli_compare(tmp_path, guide):
    for name, size in (("small", 200), ("large", 600)):
        (tmp_path / f"{name}.jsonl").write_text("\n".join(json.dumps(c) for c in fixed_size(guide, size)), encoding="utf-8")
    out = tmp_path / "cmp.html"
    code = main(["compare", str(tmp_path / "small.jsonl"), str(tmp_path / "large.jsonl"), "-s", str(FIXTURES / "guide.md"), "-o", str(out), "--color-by", "size"])
    assert code == 0
    page = out.read_text(encoding="utf-8")
    assert "Run: small" in page and '<body data-color="size">' in page


def test_cli_reads_scores_from_chunk_files(tmp_path):
    chunks = tmp_path / "hits.jsonl"
    chunks.write_text('{"text": "Alpha one.", "score": 0.9}\n{"text": "Beta two.", "score": 0.4}\n', encoding="utf-8")
    source = tmp_path / "doc.md"
    source.write_text(TEXT, encoding="utf-8")
    out = tmp_path / "r.html"
    assert main(["report", str(chunks), "-s", str(source), "--query", "alpha", "-o", str(out)]) == 0
    assert "Query: <q>alpha</q>" in out.read_text(encoding="utf-8")


def test_compare_with_scores_for_one_run(guide):
    small = fixed_size(guide, 200)
    result = chunkscope.compare({"small": small, "large": fixed_size(guide, 600)}, source=guide,
                                scores={"small": [i / 10 for i in range(len(small))]}, query="q")
    assert all(c.score is not None for c in result.documents[0].chunks)
    assert all(c.score is None for c in result.documents[1].chunks)
    with pytest.raises(ValueError, match="run labels"):
        chunkscope.compare({"a": small}, source=guide, scores=[0.1])
