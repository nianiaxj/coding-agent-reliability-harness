import pytest
from paginator import paginate


def test_first_page_basic():
    res = paginate([1, 2, 3, 4, 5], page=1, per_page=2)
    assert res["items"] == [1, 2]
    assert res["total_pages"] == 3
    assert res["has_next"] is True
    assert res["has_prev"] is False


def test_last_partial_page():
    res = paginate([1, 2, 3, 4, 5], page=3, per_page=2)
    assert res["items"] == [5]
    assert res["has_next"] is False
    assert res["has_prev"] is True


def test_empty_items():
    res = paginate([], page=1, per_page=5)
    assert res["items"] == []
    assert res["total_pages"] == 0
    assert res["has_next"] is False


def test_invalid_args():
    with pytest.raises(ValueError):
        paginate([1, 2], page=0)
    with pytest.raises(ValueError):
        paginate([1, 2], per_page=0)
