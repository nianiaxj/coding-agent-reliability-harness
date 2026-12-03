from simple_csv import parse_csv_line


def test_plain_row():
    assert parse_csv_line("a,b,c") == ["a", "b", "c"]


def test_quoted_comma():
    assert parse_csv_line('1,"Bengaluru, KA",560001') == ["1", "Bengaluru, KA", "560001"]


def test_escaped_double_quotes():
    assert parse_csv_line('"He said ""hi""",ok') == ['He said "hi"', "ok"]


def test_empty_fields():
    assert parse_csv_line("a,,c,") == ["a", "", "c", ""]
