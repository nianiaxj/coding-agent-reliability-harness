"""URL query string helper."""


def update_query(url: str, updates: dict) -> str:
    # BUG: breaks when URL already has `?` or `#fragment`, and fails to drop None values
    qs = "&".join(f"{k}={v}" for k, v in updates.items())
    return f"{url}?{qs}"
