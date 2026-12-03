"""Extract (label, url) tuples from Markdown text."""

import re


def extract_links(markdown: str) -> list[tuple[str, str]]:
    # BUG: matches images `![alt](img.png)` and links inside backtick inline code
    return re.findall(r"\[([^\]]+)\]\(([^)]+)\)", markdown)
