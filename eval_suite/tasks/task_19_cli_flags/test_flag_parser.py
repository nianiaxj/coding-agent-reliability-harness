from flag_parser import parse_flags


def test_equals_and_space_flags():
    flags, pos = parse_flags(["--model=qwen", "--steps", "5", "run.py"])
    assert flags == {"model": "qwen", "steps": "5"}
    assert pos == ["run.py"]


def test_boolean_flags():
    flags, pos = parse_flags(["--verbose", "--dry-run", "--out", "a.json"])
    assert flags == {"verbose": True, "dry-run": True, "out": "a.json"}
    assert pos == []


def test_trailing_boolean_flag():
    flags, pos = parse_flags(["input.txt", "--force"])
    assert flags == {"force": True}
    assert pos == ["input.txt"]
