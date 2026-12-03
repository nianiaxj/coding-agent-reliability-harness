from md_links import extract_links


def test_basic_links():
    md = "Read [Docs](https://example.com) and [FAQ](https://example.com/faq)."
    assert extract_links(md) == [
        ("Docs", "https://example.com"),
        ("FAQ", "https://example.com/faq"),
    ]


def test_ignores_images():
    md = "Logo: ![alt](logo.png) and link [Home](https://home.test)"
    assert extract_links(md) == [("Home", "https://home.test")]


def test_ignores_inline_code():
    md = "Example syntax `[not](a_link)` and real [Yes](https://ok.test)"
    assert extract_links(md) == [("Yes", "https://ok.test")]
