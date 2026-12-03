from matrix import rotate_cw


def test_square_matrix():
    src = [[1, 2, 3], [4, 5, 6], [7, 8, 9]]
    assert rotate_cw(src) == [[7, 4, 1], [8, 5, 2], [9, 6, 3]]
    assert src == [[1, 2, 3], [4, 5, 6], [7, 8, 9]]


def test_rectangular_matrix():
    src = [[1, 2, 3], [4, 5, 6]]
    assert rotate_cw(src) == [[4, 1], [5, 2], [6, 3]]


def test_empty():
    assert rotate_cw([]) == []
