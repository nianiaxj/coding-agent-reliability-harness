from intervals import merge_intervals


def test_unsorted_overlapping():
    assert merge_intervals([(5, 7), (1, 3), (2, 6)]) == [(1, 7)]


def test_nested_interval():
    assert merge_intervals([(1, 10), (2, 5), (3, 4)]) == [(1, 10)]


def test_touching_intervals():
    assert merge_intervals([(1, 3), (3, 5), (5, 8)]) == [(1, 8)]


def test_empty_and_single():
    assert merge_intervals([]) == []
    assert merge_intervals([(4, 4)]) == [(4, 4)]
