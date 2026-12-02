import json

from chunkscope.cli import main

from conftest import FIXTURES, fixed_size


def write_jsonl(path, chunks):
    path.write_text("\n".join(json.dumps(c) for c in chunks) + "\n", encoding="utf-8")


def test_report_command(tmp_path, guide, capsys):
    chunks = tmp_path / "chunks.jsonl"
    write_jsonl(chunks, fixed_size(guide, 300))
    out = tmp_path / "report.html"
    code = main(["report", str(chunks), "--source", str(FIXTURES / "guide.md"), "-o", str(out), "--tokenizer", "words"])
    assert code == 0
    assert out.exists()
    assert "chunks" in capsys.readouterr().out


def test_source_dir_resolves_doc_ids(tmp_path, guide):
    chunks = tmp_path / "chunks.json"
    chunks.write_text(json.dumps([dict(c, doc_id="guide.md") for c in fixed_size(guide, 300)]), encoding="utf-8")
    out = tmp_path / "report.html"
    assert main(["report", str(chunks), "--source-dir", str(FIXTURES), "-o", str(out)]) == 0
    assert 'data-tab="source"' in out.read_text(encoding="utf-8")


def test_source_dir_never_reads_outside_the_directory(tmp_path):
    chunks = tmp_path / "chunks.jsonl"
    write_jsonl(chunks, [{"text": "x", "doc_id": "../conftest.py"}])
    out = tmp_path / "report.html"
    assert main(["report", str(chunks), "--source-dir", str(FIXTURES), "-o", str(out)]) == 0
    assert "FIXTURES" not in out.read_text(encoding="utf-8")


def test_fail_on_error_exit_code(tmp_path):
    chunks = tmp_path / "chunks.jsonl"
    write_jsonl(chunks, [{"text": "x" * 100}])
    out = tmp_path / "r.html"
    assert main(["report", str(chunks), "--max-tokens", "10", "--fail-on", "error", "-o", str(out)]) == 3


def test_bad_json_line_is_a_clear_error(tmp_path, capsys):
    chunks = tmp_path / "chunks.jsonl"
    chunks.write_text('{"text": "ok"}\n{broken\n', encoding="utf-8")
    assert main(["report", str(chunks), "-o", str(tmp_path / "r.html")]) == 1
    assert "chunks.jsonl:2" in capsys.readouterr().err
