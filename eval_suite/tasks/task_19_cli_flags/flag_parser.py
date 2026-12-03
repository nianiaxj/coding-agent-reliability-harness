"""Minimal CLI argv parser."""


def parse_flags(argv: list[str]) -> tuple[dict, list[str]]:
    flags: dict = {}
    positionals: list[str] = []
    i = 0
    while i < len(argv):
        tok = argv[i]
        if tok.startswith("--"):
            # BUG 1: ignores `--key=value` syntax
            # BUG 2: crashes or eats next flag when a boolean flag has no value
            key = tok[2:]
            flags[key] = argv[i + 1]
            i += 2
        else:
            positionals.append(tok)
            i += 1
    return flags, positionals
