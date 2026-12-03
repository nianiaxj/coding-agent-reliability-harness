"""Semantic version comparator."""


def compare_versions(a: str, b: str) -> int:
    # BUG: string comparison thinks "1.10.0" < "1.2.0" and ignores prerelease order
    if a == b:
        return 0
    return -1 if a < b else 1


def sort_versions(versions: list[str]) -> list[str]:
    from functools import cmp_to_key

    return sorted(versions, key=cmp_to_key(compare_versions))
