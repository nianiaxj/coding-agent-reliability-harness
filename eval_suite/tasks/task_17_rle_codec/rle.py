"""Run-length encoding for alphabetic strings."""


def encode(text: str) -> str:
    if not text:
        return ""
    out = []
    count = 1
    for i in range(1, len(text)):
        if text[i] == text[i - 1]:
            count += 1
        else:
            out.append(f"{text[i - 1]}{count}")
            count = 1
    # BUG 1: forgets to flush the final run!
    return "".join(out)


def decode(encoded: str) -> str:
    if not encoded:
        return ""
    # BUG 2: assumes single-digit counts (fails on "a12b3")
    out = []
    for i in range(0, len(encoded), 2):
        out.append(encoded[i] * int(encoded[i + 1]))
    return "".join(out)
