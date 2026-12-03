from url_utils import update_query


def test_add_to_plain_url():
    assert update_query("https://ex.com/search", {"q": "hello world"}) == (
        "https://ex.com/search?q=hello+world"
    )


def test_merge_and_override_existing():
    res = update_query("https://ex.com/items?page=1&sort=asc#top", {"page": "2", "limit": "20"})
    assert res == "https://ex.com/items?page=2&sort=asc&limit=20#top"


def test_remove_none_param():
    res = update_query("https://ex.com/items?page=1&debug=true", {"debug": None})
    assert res == "https://ex.com/items?page=1"
