"""Flatten nested JSON objects into dot-separated keys."""


def flatten_json(obj: dict, prefix: str = "") -> dict:
    out = {}
    for k, v in obj.items():
        key = f"{prefix}.{k}" if prefix else k
        if isinstance(v, dict):
            # BUG 1: empty dict `{}` disappears instead of mapping to `{}`
            out.update(flatten_json(v, key))
        else:
            # BUG 2: lists are not recursively flattened with index keys (e.g. `items.0`)
            out[key] = v
    return out
