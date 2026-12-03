"""Merge overlapping or touching closed intervals."""


def merge_intervals(intervals: list[tuple[int, int]]) -> list[tuple[int, int]]:
    if not intervals:
        return []
    # BUG 1: does not sort input intervals first
    merged = [intervals[0]]
    for start, end in intervals[1:]:
        last_start, last_end = merged[-1]
        # BUG 2: strict `<` misses touching intervals (e.g., (1, 3) and (3, 5))
        # BUG 3: overwrites end instead of taking max(last_end, end)
        if start < last_end:
            merged[-1] = (last_start, end)
        else:
            merged.append((start, end))
    return merged
