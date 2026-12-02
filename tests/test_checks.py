import chunkscope

from conftest import fixed_size


def codes(result, index=None):
    issues = result.issues if index is None else result.documents[0].chunks[index].issues
    return {issue.code for issue in issues}


def test_empty_chunk_is_an_error():
    result = chunkscope.analyze(["ok text", "  "], source="ok text")
    assert "empty" in codes(result, 1)


def test_size_limits():
    result = chunkscope.analyze(["a" * 50, "b" * 5], source="a" * 50 + "b" * 5, max_tokens=20, min_tokens=10)
    assert "over_limit" in codes(result, 0)
    assert "under_limit" in codes(result, 1)


def test_split_code_block(guide):
    fence = guide.index("```python")
    result = chunkscope.analyze([guide[:fence + 40], guide[fence + 40 :]], source=guide)
    assert "split_code_block" in codes(result, 0)
    assert "split_code_block" in codes(result, 1)


def test_heading_only_chunk():
    text = "# Title\n\nBody text here.\n"
    result = chunkscope.analyze(["# Title", "Body text here."], source=text)
    assert "heading_only" in codes(result, 0)


def test_mid_word_and_mid_sentence_cuts():
    text = "The quick brown fox jumps over the lazy dog. Then it rests."
    result = chunkscope.analyze([text[:12], text[12:30], text[30:]], source=text)
    assert "ends_mid_word" in codes(result, 0)  # "The quick br|own"
    assert "starts_mid_word" in codes(result, 1)
    assert "ends_mid_sentence" in codes(result, 1)  # "...jumps over" then " the lazy dog."


def test_clean_sentence_boundaries_raise_nothing():
    text = "One sentence here.\n\nAnother sentence there.\n"
    result = chunkscope.analyze(["One sentence here.", "Another sentence there."], source=text)
    assert result.issues == []


def test_table_split_mid_rows(guide):
    start = guide.index("| Pour-over")
    result = chunkscope.analyze([guide[:start], guide[start:]], source=guide)
    assert "ends_in_table" in codes(result, 0)
    assert "starts_in_table" in codes(result, 1)


def test_repeated_header_is_not_flagged_as_starting_in_a_table(guide):
    header_end = guide.index("| Espresso")
    header = guide[guide.index("| Method") : header_end]
    second = header + guide[guide.index("| French press") : guide.index("If the coffee")]
    result = chunkscope.analyze([guide[: guide.index("| French press")], second], source=guide)
    assert result.documents[0].chunks[1].status == "partial"
    assert "starts_in_table" not in codes(result, 1)


def test_duplicates_are_reported():
    result = chunkscope.analyze(["Same words.", "Same words."], source="Same words.\nSame words.\n")
    assert "duplicate" in codes(result, 1)


def test_wrong_offsets_are_reported():
    text = "First part.\nSecond part.\n"
    result = chunkscope.analyze([{"text": "Second part.", "start": 0, "end": 12}], source=text)
    assert "offset_mismatch" in codes(result, 0)


def test_gaps_are_reported(guide):
    chunks = fixed_size(guide, 200)
    del chunks[3]
    result = chunkscope.analyze(chunks, source=guide)
    doc = result.documents[0]
    assert "gaps" in {i.code for i in doc.issues}
    assert doc.coverage < 1
    assert doc.gaps[0][0] == 600


def test_partial_matches_skip_word_and_sentence_checks():
    source = "Intro words here.\n\nA long paragraph that continues for a while\nand ends here.\n"
    # Two context lines added by the chunker, then text that starts inside a word.
    chunk = "Context: doc\nSection: intro\naragraph that continues for a while\nand ends here."
    result = chunkscope.analyze([chunk], source=source)
    assert result.documents[0].chunks[0].status == "partial"
    assert not codes(result, 0) & {"starts_mid_word", "ends_mid_word", "ends_mid_sentence"}
