"""Lightweight CSV row parser."""


def parse_csv_line(line: str) -> list[str]:
    # BUG: naive split breaks on quoted commas and doubled quotes
    return [part.strip().strip('"') for part in line.split(",")]
