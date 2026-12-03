"""Configuration dictionary deep merge and dotted path lookup."""


def deep_merge(base: dict, override: dict) -> dict:
    # BUG 1: mutates base in place and does not recurse into nested dicts
    result = base
    for k, v in override.items():
        result[k] = v
    return result


def get_path(data: dict, dotted: str, default=None):
    cur = data
    for part in dotted.split("."):
        if not isinstance(cur, dict):
            return default
        # BUG 2: `cur.get(part) or default` treats 0, False, "" as missing!
        cur = cur.get(part)
        if not cur:
            return default
    return cur
