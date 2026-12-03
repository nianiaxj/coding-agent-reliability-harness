import pytest
from chunker import chunk_words


def test_short_text_single_chunk():
    assert chunk_words("hello world", chunk_size=5, overlap=2) == ["hello world"]


def test_overlapping_chunks_cover_all_words():
    text = "one two three four five six seven"
    assert chunk_words(text, chunk_size=4, overlap=2) == [
        "one two three four",
        "three four five six",
        "five six seven",
    ]


def test_exact_multiple_no_redundant_tail():
    text = "a b c d e f"
    assert chunk_words(text, chunk_size=4, overlap=2) == [
        "a b c d",
        "c d e f",
    ]


def test_invalid_overlap_raises():
    with pytest.raises(ValueError):
        chunk_words("a b c", chunk_size=3, overlap=3)
    with pytest.raises(ValueError):
        chunk_words("a b c", chunk_size=3, overlap=-1)
