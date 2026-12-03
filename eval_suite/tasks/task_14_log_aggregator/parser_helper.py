"""Parse structured log lines: `YYYY-MM-DD HH:MM:SS LEVEL message`."""


def parse_log_line(line: str) -> dict | None:
    parts = line.strip().split(" ")
    if len(parts) < 4:
        return None
    # BUG: only keeps first word of message and doesn't uppercase level
    return {
        "timestamp": f"{parts[0]} {parts[1]}",
        "level": parts[2],
        "message": parts[3],
    }
