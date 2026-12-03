"""Simple list pagination utility."""


def paginate(items: list, page: int = 1, per_page: int = 10) -> dict:
    if page < 1:
        raise ValueError("page must be >= 1")
    if per_page < 1:
        raise ValueError("per_page must be >= 1")
    total = len(items)
    # BUG 1: integer floor division drops partial last page
    total_pages = total // per_page
    # BUG 2: off-by-one start/end slice
    start = page * per_page
    end = start + per_page
    page_items = items[start:end]
    return {
        "items": page_items,
        "page": page,
        "per_page": per_page,
        "total": total,
        "total_pages": total_pages,
        "has_next": page < total_pages,
        "has_prev": page > 1,
    }
