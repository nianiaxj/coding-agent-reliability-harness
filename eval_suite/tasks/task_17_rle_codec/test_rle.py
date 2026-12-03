from rle import decode, encode


def test_encode_basic():
    assert encode("aaabbc") == "a3b2c1"
    assert encode("z") == "z1"
    assert encode("") == ""


def test_decode_multi_digit():
    assert decode("a12b3") == "a" * 12 + "b" * 3
    assert decode("") == ""


def test_round_trip():
    sample = "x" * 15 + "y" * 2 + "z" * 11
    assert decode(encode(sample)) == sample
