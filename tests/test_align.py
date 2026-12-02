from chunkscope.align import align_chunks
from chunkscope.models import Chunk

SOURCE = "Alpha beta gamma.\n\nDelta epsilon zeta.\n\nAlpha beta gamma.\n"


def test_offsets_that_match_are_exact():
    [result] = align_chunks(SOURCE, [Chunk("Delta epsilon zeta.", start=19, end=38)])
    assert (result.status, result.start, result.end, result.offsets_mismatch) == ("exact", 19, 38, False)


def test_wrong_offsets_are_relocated_and_reported():
    [result] = align_chunks(SOURCE, [Chunk("Delta epsilon zeta.", start=0, end=19)])
    assert (result.status, result.start, result.offsets_mismatch) == ("exact", 19, True)


def test_offsets_out_of_range_fall_back_to_search():
    [result] = align_chunks(SOURCE, [Chunk("Delta epsilon zeta.", start=500, end=600)])
    assert result.start == 19


def test_text_only_chunks_are_found():
    results = align_chunks(SOURCE, [Chunk("Alpha beta gamma."), Chunk("Delta epsilon zeta.")])
    assert [(r.status, r.start) for r in results] == [("exact", 0), ("exact", 19)]


def test_duplicate_text_maps_to_successive_occurrences():
    results = align_chunks(SOURCE, [Chunk("Alpha beta gamma."), Chunk("Alpha beta gamma.")])
    assert [r.start for r in results] == [0, 40]


def test_overlapping_chunks():
    text = "abcdefghijklmnopqrstuvwxyz"
    results = align_chunks(text, [Chunk("abcdefghij"), Chunk("hijklmnopq"), Chunk("opqrstuvwxyz")])
    assert [(r.start, r.end) for r in results] == [(0, 10), (7, 17), (14, 26)]


def test_whitespace_differences_are_normalized():
    [result] = align_chunks(SOURCE, [Chunk("Alpha   beta\ngamma. Delta epsilon zeta.")])
    assert (result.status, result.start, result.end) == ("normalized", 0, 38)


def test_transformed_chunk_is_partial():
    source = "## Prices\n\n| Item | Price |\n|---|---|\n| Tea | 2 |\n| Cake | 4 |\n| Bread | 3 |\n| Juice | 5 |\n"
    # A chunker that repeats the table header in front of later rows.
    chunk = Chunk("| Item | Price |\n|---|---|\n| Bread | 3 |\n| Juice | 5 |")
    [first, second] = align_chunks(source, [Chunk("| Item | Price |\n|---|---|\n| Tea | 2 |\n| Cake | 4 |"), chunk])
    assert first.status == "exact"
    assert second.status == "partial"
    assert source[second.start : second.end] == "| Bread | 3 |\n| Juice | 5 |"
    assert 0.5 <= second.ratio < 1


def test_context_header_added_by_chunker_is_partial():
    source = "First paragraph about bees and their hives.\n\nSecond paragraph about honey harvests in autumn.\n"
    chunk = Chunk("Document: Bees guide\nSection: Honey\nSecond paragraph about honey harvests in autumn.")
    [result] = align_chunks(source, [chunk])
    assert result.status == "partial"
    assert source[result.start : result.end] == "Second paragraph about honey harvests in autumn."


def test_text_not_in_source_is_unmatched():
    [result] = align_chunks(SOURCE, [Chunk("Completely different words that never appear anywhere.")])
    assert (result.status, result.start) == ("unmatched", None)


def test_empty_chunk_is_unmatched():
    [result] = align_chunks(SOURCE, [Chunk("   ")])
    assert result.status == "unmatched"


def test_repeated_header_with_a_single_row_is_partial():
    source = "| Term | Meaning |\n|---|---|\n| Alpha | First letter |\n| Omega | Last letter of the alphabet |\n"
    first = Chunk("| Term | Meaning |\n|---|---|\n| Alpha | First letter |")
    second = Chunk("| Term | Meaning |\n|---|---|\n| Omega | Last letter of the alphabet |")
    results = align_chunks(source, [first, second])
    assert results[1].status == "partial"
    assert source[results[1].start : results[1].end] == "| Omega | Last letter of the alphabet |"
