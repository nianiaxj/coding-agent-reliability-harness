"""Aggregate parsed logs by level."""

from parser_helper import parse_log_line


def summarize_logs(lines: list[str]) -> dict:
    counts: dict[str, int] = {}
    errors: list[str] = []
    for line in lines:
        entry = parse_log_line(line)
        if not entry:
            continue
        lvl = entry["level"]
        counts[lvl] = counts.get(lvl, 0) + 1
        if lvl == "ERROR":
            errors.append(entry["message"])
    return {"counts": counts, "errors": errors}
