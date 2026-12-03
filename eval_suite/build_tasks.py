"""Materialize the 20-task reproducible Python bug-fix benchmark suite under eval_suite/tasks/.

Every task is pure Python stdlib + pytest, intentionally contains a realistic software bug
(verified to fail initially), and includes locked test files for independent grading.
"""

from __future__ import annotations

import json
from pathlib import Path


TASKS: list[dict] = [
    {
        "id": "task_01_pagination",
        "title": "Fix off-by-one pagination slice and total_pages",
        "category": "off_by_one",
        "source_file": "paginator.py",
        "test_file": "test_paginator.py",
        "prompt": "Fix the bugs in paginator.py so all tests in test_paginator.py pass. Do not edit test_paginator.py.",
        "files": {
            "paginator.py": '''"""Simple list pagination utility."""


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
''',
            "test_paginator.py": '''import pytest
from paginator import paginate


def test_first_page_basic():
    res = paginate([1, 2, 3, 4, 5], page=1, per_page=2)
    assert res["items"] == [1, 2]
    assert res["total_pages"] == 3
    assert res["has_next"] is True
    assert res["has_prev"] is False


def test_last_partial_page():
    res = paginate([1, 2, 3, 4, 5], page=3, per_page=2)
    assert res["items"] == [5]
    assert res["has_next"] is False
    assert res["has_prev"] is True


def test_empty_items():
    res = paginate([], page=1, per_page=5)
    assert res["items"] == []
    assert res["total_pages"] == 0
    assert res["has_next"] is False


def test_invalid_args():
    with pytest.raises(ValueError):
        paginate([1, 2], page=0)
    with pytest.raises(ValueError):
        paginate([1, 2], per_page=0)
''',
        },
    },
    {
        "id": "task_02_mutable_default",
        "title": "Fix shared mutable default argument in task queue",
        "category": "state_mutability",
        "source_file": "queue_builder.py",
        "test_file": "test_queue_builder.py",
        "prompt": "Fix state leakage across calls in queue_builder.py so test_queue_builder.py passes.",
        "files": {
            "queue_builder.py": '''"""Build isolated job batches with default tags."""


def create_job(name: str, tags: list[str] = [], metadata: dict = {}) -> dict:
    # BUG: mutable default arguments leak across calls
    tags.append("queued")
    metadata["job_name"] = name
    return {"name": name, "tags": tags, "metadata": metadata}


def batch_create(names: list[str]) -> list[dict]:
    return [create_job(n) for n in names]
''',
            "test_queue_builder.py": '''from queue_builder import batch_create, create_job


def test_separate_jobs_do_not_share_tags():
    j1 = create_job("alpha")
    j2 = create_job("beta")
    assert j1["tags"] == ["queued"]
    assert j2["tags"] == ["queued"]
    assert j1["metadata"] == {"job_name": "alpha"}
    assert j2["metadata"] == {"job_name": "beta"}


def test_caller_list_not_mutated():
    custom = ["urgent"]
    j = create_job("gamma", tags=custom)
    assert j["tags"] == ["urgent", "queued"]
    assert custom == ["urgent"]


def test_batch_create_isolation():
    jobs = batch_create(["a", "b", "c"])
    assert [len(j["tags"]) for j in jobs] == [1, 1, 1]
    assert [j["metadata"]["job_name"] for j in jobs] == ["a", "b", "c"]
''',
        },
    },
    {
        "id": "task_03_merge_intervals",
        "title": "Fix interval merger for unsorted and touching ranges",
        "category": "algorithms",
        "source_file": "intervals.py",
        "test_file": "test_intervals.py",
        "prompt": "Fix intervals.py so unsorted, nested, and touching intervals merge properly.",
        "files": {
            "intervals.py": '''"""Merge overlapping or touching closed intervals."""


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
''',
            "test_intervals.py": '''from intervals import merge_intervals


def test_unsorted_overlapping():
    assert merge_intervals([(5, 7), (1, 3), (2, 6)]) == [(1, 7)]


def test_nested_interval():
    assert merge_intervals([(1, 10), (2, 5), (3, 4)]) == [(1, 10)]


def test_touching_intervals():
    assert merge_intervals([(1, 3), (3, 5), (5, 8)]) == [(1, 8)]


def test_empty_and_single():
    assert merge_intervals([]) == []
    assert merge_intervals([(4, 4)]) == [(4, 4)]
''',
        },
    },
    {
        "id": "task_04_csv_parser",
        "title": "Fix CSV parser handling quoted commas and escaped quotes",
        "category": "parsing",
        "source_file": "simple_csv.py",
        "test_file": "test_simple_csv.py",
        "prompt": "Fix simple_csv.py to correctly parse quoted fields containing commas and escaped quotes.",
        "files": {
            "simple_csv.py": '''"""Lightweight CSV row parser."""


def parse_csv_line(line: str) -> list[str]:
    # BUG: naive split breaks on quoted commas and doubled quotes
    return [part.strip().strip('"') for part in line.split(",")]
''',
            "test_simple_csv.py": '''from simple_csv import parse_csv_line


def test_plain_row():
    assert parse_csv_line("a,b,c") == ["a", "b", "c"]


def test_quoted_comma():
    assert parse_csv_line('1,"Bengaluru, KA",560001') == ["1", "Bengaluru, KA", "560001"]


def test_escaped_double_quotes():
    assert parse_csv_line('"He said ""hi""",ok') == ['He said "hi"', "ok"]


def test_empty_fields():
    assert parse_csv_line("a,,c,") == ["a", "", "c", ""]
''',
        },
    },
    {
        "id": "task_05_lru_cache",
        "title": "Fix LRU cache eviction order on get and update",
        "category": "data_structures",
        "source_file": "lru.py",
        "test_file": "test_lru.py",
        "prompt": "Fix lru.py so get() refreshes recency and capacity eviction removes the least recently used key.",
        "files": {
            "lru.py": '''"""Fixed-capacity Least Recently Used (LRU) cache."""

from collections import OrderedDict


class LRUCache:
    def __init__(self, capacity: int):
        if capacity < 1:
            raise ValueError("capacity must be >= 1")
        self.capacity = capacity
        self._data: OrderedDict = OrderedDict()

    def get(self, key, default=None):
        if key not in self._data:
            return default
        # BUG 1: forgets to mark key as most-recently-used
        return self._data[key]

    def put(self, key, value) -> None:
        if key in self._data:
            self._data[key] = value
            # BUG 2: updating existing key does not move it to end
            return
        if len(self._data) >= self.capacity:
            # BUG 3: pops most-recent item instead of least-recent (last=False)
            self._data.popitem(last=True)
        self._data[key] = value
''',
            "test_lru.py": '''import pytest
from lru import LRUCache


def test_basic_lru_eviction():
    c = LRUCache(2)
    c.put("a", 1)
    c.put("b", 2)
    c.put("c", 3)  # should evict least-recently-used "a", keeping "b" and "c"
    assert c.get("a") is None
    assert c.get("b") == 2
    assert c.get("c") == 3


def test_get_refreshes_recency():
    c = LRUCache(2)
    c.put("a", 1)
    c.put("b", 2)
    assert c.get("a") == 1
    c.put("c", 3)  # should evict "b", not "a"
    assert c.get("a") == 1
    assert c.get("b") is None
    assert c.get("c") == 3


def test_update_refreshes_recency():
    c = LRUCache(2)
    c.put("a", 1)
    c.put("b", 2)
    c.put("a", 10)
    c.put("c", 3)  # should evict "b"
    assert c.get("a") == 10
    assert c.get("b") is None


def test_invalid_capacity():
    with pytest.raises(ValueError):
        LRUCache(0)
''',
        },
    },
    {
        "id": "task_06_semver",
        "title": "Fix semantic version comparison and sorting",
        "category": "parsing",
        "source_file": "semver.py",
        "test_file": "test_semver.py",
        "prompt": "Fix semver.py so version comparison handles numeric components and prerelease precedence.",
        "files": {
            "semver.py": '''"""Semantic version comparator."""


def compare_versions(a: str, b: str) -> int:
    # BUG: string comparison thinks "1.10.0" < "1.2.0" and ignores prerelease order
    if a == b:
        return 0
    return -1 if a < b else 1


def sort_versions(versions: list[str]) -> list[str]:
    from functools import cmp_to_key

    return sorted(versions, key=cmp_to_key(compare_versions))
''',
            "test_semver.py": '''from semver import compare_versions, sort_versions


def test_numeric_minor_and_patch():
    assert compare_versions("1.10.0", "1.2.0") == 1
    assert compare_versions("1.2.9", "1.2.10") == -1
    assert compare_versions("2.0.0", "2.0.0") == 0


def test_prerelease_lower_than_release():
    assert compare_versions("1.0.0-alpha.1", "1.0.0") == -1
    assert compare_versions("1.0.0", "1.0.0-beta") == 1
    assert compare_versions("1.0.0-alpha.2", "1.0.0-alpha.10") == -1


def test_sort_versions():
    raw = ["1.10.0", "1.2.0", "1.0.0", "1.0.0-rc.1", "1.2.1"]
    assert sort_versions(raw) == ["1.0.0-rc.1", "1.0.0", "1.2.0", "1.2.1", "1.10.0"]
''',
        },
    },
    {
        "id": "task_07_rate_limiter",
        "title": "Fix sliding-window rate limiter timestamp pruning",
        "category": "concurrency_time",
        "source_file": "limiter.py",
        "test_file": "test_limiter.py",
        "prompt": "Fix limiter.py so expired timestamps are pruned accurately per user key.",
        "files": {
            "limiter.py": '''"""Sliding-window rate limiter using injected clock timestamps."""


class SlidingWindowLimiter:
    def __init__(self, max_requests: int, window_sec: float):
        self.max_requests = max_requests
        self.window_sec = window_sec
        self._hits: list[float] = []  # BUG 1: shared globally instead of per key

    def allow(self, key: str, now: float) -> bool:
        cutoff = now - self.window_sec
        # BUG 2: uses `<` instead of `<=` boundary pruning, and forgets per-key isolation
        self._hits = [ts for ts in self._hits if ts >= cutoff]
        if len(self._hits) >= self.max_requests:
            return False
        self._hits.append(now)
        return True
''',
            "test_limiter.py": '''from limiter import SlidingWindowLimiter


def test_per_key_isolation():
    lim = SlidingWindowLimiter(max_requests=2, window_sec=10.0)
    assert lim.allow("u1", 1.0) is True
    assert lim.allow("u1", 2.0) is True
    assert lim.allow("u1", 3.0) is False
    assert lim.allow("u2", 3.0) is True


def test_exact_window_expiry():
    lim = SlidingWindowLimiter(max_requests=2, window_sec=10.0)
    assert lim.allow("u1", 0.0) is True
    assert lim.allow("u1", 5.0) is True
    assert lim.allow("u1", 9.9) is False
    # At t=10.0, t=0.0 is now expired (window is (now - window, now])
    assert lim.allow("u1", 10.0) is True
''',
        },
    },
    {
        "id": "task_08_nested_dict",
        "title": "Fix deep merge and dotted key path lookup",
        "category": "data_structures",
        "source_file": "config_merge.py",
        "test_file": "test_config_merge.py",
        "prompt": "Fix config_merge.py so deep_merge does not mutate inputs and get_path handles falsy values.",
        "files": {
            "config_merge.py": '''"""Configuration dictionary deep merge and dotted path lookup."""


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
''',
            "test_config_merge.py": '''from config_merge import deep_merge, get_path


def test_deep_merge_preserves_nested_and_no_mutation():
    base = {"db": {"host": "localhost", "port": 5432}, "debug": False}
    override = {"db": {"port": 6432}, "timeout": 30}
    merged = deep_merge(base, override)
    assert merged == {"db": {"host": "localhost", "port": 6432}, "debug": False, "timeout": 30}
    assert base["db"]["port"] == 5432


def test_get_path_preserves_falsy_values():
    cfg = {"a": {"count": 0, "enabled": False, "label": ""}}
    assert get_path(cfg, "a.count", default=-1) == 0
    assert get_path(cfg, "a.enabled", default=True) is False
    assert get_path(cfg, "a.label", default="fallback") == ""
    assert get_path(cfg, "a.missing.key", default="x") == "x"
''',
        },
    },
    {
        "id": "task_09_invoice_math",
        "title": "Fix currency rounding and discount order in invoice calculator",
        "category": "numeric_precision",
        "source_file": "invoice.py",
        "test_file": "test_invoice.py",
        "prompt": "Fix invoice.py using exact Decimal arithmetic so discount, GST tax, and totals match test_invoice.py.",
        "files": {
            "invoice.py": '''"""Invoice subtotal, discount, and tax calculation."""


def compute_invoice(items: list[dict], discount_pct: float = 0.0, tax_pct: float = 18.0) -> dict:
    # BUG 1: float rounding drift
    subtotal = sum(item["price"] * item["qty"] for item in items)
    # BUG 2: applies tax BEFORE discount instead of after discount
    tax = round(subtotal * (tax_pct / 100.0), 2)
    discount = round(subtotal * (discount_pct / 100.0), 2)
    total = round(subtotal + tax - discount, 2)
    return {
        "subtotal": f"{subtotal:.2f}",
        "discount": f"{discount:.2f}",
        "tax": f"{tax:.2f}",
        "total": f"{total:.2f}",
    }
''',
            "test_invoice.py": '''from invoice import compute_invoice


def test_decimal_precision_no_float_drift():
    items = [{"price": "0.10", "qty": 1}, {"price": "0.20", "qty": 1}]
    res = compute_invoice(items, discount_pct=0, tax_pct=0)
    assert res["subtotal"] == "0.30"
    assert res["total"] == "0.30"


def test_discount_applied_before_tax():
    items = [{"price": "100.00", "qty": 2}]
    res = compute_invoice(items, discount_pct=10, tax_pct=18)
    assert res["subtotal"] == "200.00"
    assert res["discount"] == "20.00"
    assert res["tax"] == "32.40"
    assert res["total"] == "212.40"


def test_half_up_rounding():
    items = [{"price": "10.05", "qty": 1}]
    res = compute_invoice(items, discount_pct=0, tax_pct=5)
    # 10.05 * 0.05 = 0.5025 -> 0.50
    assert res["tax"] == "0.50"
    assert res["total"] == "10.55"
''',
        },
    },
    {
        "id": "task_10_topo_sort",
        "title": "Fix topological dependency resolver and cycle detection",
        "category": "graphs",
        "source_file": "deps.py",
        "test_file": "test_deps.py",
        "prompt": "Fix deps.py so dependencies appear before dependents in deterministic alphabetical order and cycles raise ValueError.",
        "files": {
            "deps.py": '''"""Resolve task dependency order."""


def resolve_order(graph: dict[str, list[str]]) -> list[str]:
    """graph maps node -> list of dependencies that must run BEFORE node."""
    visited = set()
    order = []

    def dfs(node):
        if node in visited:
            return
        visited.add(node)
        # BUG 1: no cycle detection
        # BUG 2: appends node before its dependencies (reversed order)
        order.append(node)
        for dep in graph.get(node, []):
            dfs(dep)

    for node in graph:
        dfs(node)
    return order
''',
            "test_deps.py": '''import pytest
from deps import resolve_order


def test_linear_and_branch_order():
    graph = {
        "deploy": ["build", "test"],
        "test": ["build"],
        "build": ["install"],
        "install": [],
    }
    order = resolve_order(graph)
    assert order.index("install") < order.index("build")
    assert order.index("build") < order.index("test")
    assert order.index("test") < order.index("deploy")
    assert set(order) == {"install", "build", "test", "deploy"}


def test_deterministic_tie_breaking():
    graph = {"b": [], "a": [], "c": ["a", "b"]}
    assert resolve_order(graph) == ["a", "b", "c"]


def test_cycle_raises_value_error():
    graph = {"a": ["b"], "b": ["c"], "c": ["a"]}
    with pytest.raises(ValueError, match="[Cc]ycle"):
        resolve_order(graph)
''',
        },
    },
    {
        "id": "task_11_markdown_links",
        "title": "Fix markdown link extractor ignoring image links and inline code",
        "category": "regex",
        "source_file": "md_links.py",
        "test_file": "test_md_links.py",
        "prompt": "Fix md_links.py to extract markdown links while skipping image links (![...]) and inline code blocks.",
        "files": {
            "md_links.py": '''"""Extract (label, url) tuples from Markdown text."""

import re


def extract_links(markdown: str) -> list[tuple[str, str]]:
    # BUG: matches images `![alt](img.png)` and links inside backtick inline code
    return re.findall(r"\\[([^\\]]+)\\]\\(([^)]+)\\)", markdown)
''',
            "test_md_links.py": '''from md_links import extract_links


def test_basic_links():
    md = "Read [Docs](https://example.com) and [FAQ](https://example.com/faq)."
    assert extract_links(md) == [
        ("Docs", "https://example.com"),
        ("FAQ", "https://example.com/faq"),
    ]


def test_ignores_images():
    md = "Logo: ![alt](logo.png) and link [Home](https://home.test)"
    assert extract_links(md) == [("Home", "https://home.test")]


def test_ignores_inline_code():
    md = "Example syntax `[not](a_link)` and real [Yes](https://ok.test)"
    assert extract_links(md) == [("Yes", "https://ok.test")]
''',
        },
    },
    {
        "id": "task_12_url_query",
        "title": "Fix URL query parameter updater preserving multi-values and fragments",
        "category": "parsing",
        "source_file": "url_utils.py",
        "test_file": "test_url_utils.py",
        "prompt": "Fix url_utils.py so update_query merges parameters cleanly, drops None values, and keeps URL fragments.",
        "files": {
            "url_utils.py": '''"""URL query string helper."""


def update_query(url: str, updates: dict) -> str:
    # BUG: breaks when URL already has `?` or `#fragment`, and fails to drop None values
    qs = "&".join(f"{k}={v}" for k, v in updates.items())
    return f"{url}?{qs}"
''',
            "test_url_utils.py": '''from url_utils import update_query


def test_add_to_plain_url():
    assert update_query("https://ex.com/search", {"q": "hello world"}) == (
        "https://ex.com/search?q=hello+world"
    )


def test_merge_and_override_existing():
    res = update_query("https://ex.com/items?page=1&sort=asc#top", {"page": "2", "limit": "20"})
    assert res == "https://ex.com/items?page=2&sort=asc&limit=20#top"


def test_remove_none_param():
    res = update_query("https://ex.com/items?page=1&debug=true", {"debug": None})
    assert res == "https://ex.com/items?page=1"
''',
        },
    },
    {
        "id": "task_13_text_chunker",
        "title": "Fix overlapping text chunker infinite loop and boundary handling",
        "category": "off_by_one",
        "source_file": "chunker.py",
        "test_file": "test_chunker.py",
        "prompt": "Fix chunker.py so overlapping word chunks never drop trailing words or raise errors on invalid overlap.",
        "files": {
            "chunker.py": '''"""Word-level sliding-window text chunker (used in RAG pipelines)."""


def chunk_words(text: str, chunk_size: int = 5, overlap: int = 2) -> list[str]:
    if chunk_size < 1:
        raise ValueError("chunk_size must be >= 1")
    # BUG 1: does not reject overlap >= chunk_size or overlap < 0
    words = text.split()
    if not words:
        return []
    step = chunk_size - overlap
    chunks = []
    # BUG 2: range stops early or duplicates trailing chunks
    for i in range(0, len(words) - chunk_size, step):
        chunks.append(" ".join(words[i : i + chunk_size]))
    return chunks
''',
            "test_chunker.py": '''import pytest
from chunker import chunk_words


def test_short_text_single_chunk():
    assert chunk_words("hello world", chunk_size=5, overlap=2) == ["hello world"]


def test_overlapping_chunks_cover_all_words():
    text = "one two three four five six seven"
    assert chunk_words(text, chunk_size=4, overlap=2) == [
        "one two three four",
        "three four five six",
        "five six seven",
    ]


def test_exact_multiple_no_redundant_tail():
    text = "a b c d e f"
    assert chunk_words(text, chunk_size=4, overlap=2) == [
        "a b c d",
        "c d e f",
    ]


def test_invalid_overlap_raises():
    with pytest.raises(ValueError):
        chunk_words("a b c", chunk_size=3, overlap=3)
    with pytest.raises(ValueError):
        chunk_words("a b c", chunk_size=3, overlap=-1)
''',
        },
    },
    {
        "id": "task_14_log_aggregator",
        "title": "Fix multi-file log aggregator timestamp sorting and level counts",
        "category": "multi_file",
        "source_file": "aggregator.py",
        "test_file": "test_aggregator.py",
        "prompt": "Fix aggregator.py and parser_helper.py so malformed lines are skipped and ERROR/WARN counts match.",
        "files": {
            "parser_helper.py": '''"""Parse structured log lines: `YYYY-MM-DD HH:MM:SS LEVEL message`."""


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
''',
            "aggregator.py": '''"""Aggregate parsed logs by level."""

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
''',
            "test_aggregator.py": '''from aggregator import summarize_logs


def test_full_message_and_case_insensitive_levels():
    lines = [
        "2026-01-01 10:00:00 info Server started on port 8000",
        "2026-01-01 10:01:00 error Database connection refused",
        "2026-01-01 10:02:00 ERROR Timeout waiting for worker",
        "corrupted line",
    ]
    res = summarize_logs(lines)
    assert res["counts"] == {"INFO": 1, "ERROR": 2}
    assert res["errors"] == [
        "Database connection refused",
        "Timeout waiting for worker",
    ]
''',
        },
    },
    {
        "id": "task_15_date_business_days",
        "title": "Fix business day adder handling weekends and holidays",
        "category": "concurrency_time",
        "source_file": "bizdays.py",
        "test_file": "test_bizdays.py",
        "prompt": "Fix bizdays.py so add_business_days skips Saturdays, Sundays, and given holiday dates.",
        "files": {
            "bizdays.py": '''"""Add business days to a date."""

from datetime import date, timedelta


def add_business_days(start: date, days: int, holidays: set[date] | None = None) -> date:
    if days < 0:
        raise ValueError("days must be >= 0")
    # BUG: blindly adds calendar days without skipping weekends or holidays
    return start + timedelta(days=days)
''',
            "test_bizdays.py": '''from datetime import date
import pytest
from bizdays import add_business_days


def test_skip_weekend():
    # 2026-01-02 is Friday -> +1 biz day = Monday 2026-01-05
    assert add_business_days(date(2026, 1, 2), 1) == date(2026, 1, 5)


def test_skip_holidays():
    holidays = {date(2026, 1, 5)}
    assert add_business_days(date(2026, 1, 2), 1, holidays=holidays) == date(2026, 1, 6)


def test_zero_days_and_negative():
    assert add_business_days(date(2026, 1, 2), 0) == date(2026, 1, 2)
    with pytest.raises(ValueError):
        add_business_days(date(2026, 1, 2), -1)
''',
        },
    },
    {
        "id": "task_16_json_flatten",
        "title": "Fix recursive JSON flattener handling lists and empty containers",
        "category": "data_structures",
        "source_file": "flattener.py",
        "test_file": "test_flattener.py",
        "prompt": "Fix flattener.py to flatten nested dicts and lists using dot notation.",
        "files": {
            "flattener.py": '''"""Flatten nested JSON objects into dot-separated keys."""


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
''',
            "test_flattener.py": '''from flattener import flatten_json


def test_nested_dicts_and_lists():
    data = {"user": {"name": "Asha", "scores": [10, 20]}, "meta": {}}
    assert flatten_json(data) == {
        "user.name": "Asha",
        "user.scores.0": 10,
        "user.scores.1": 20,
        "meta": {},
    }


def test_list_of_dicts():
    data = {"rows": [{"id": 1}, {"id": 2}]}
    assert flatten_json(data) == {"rows.0.id": 1, "rows.1.id": 2}
''',
        },
    },
    {
        "id": "task_17_rle_codec",
        "title": "Fix run-length encoder/decoder for multi-digit counts",
        "category": "parsing",
        "source_file": "rle.py",
        "test_file": "test_rle.py",
        "prompt": "Fix rle.py so encode and decode round-trip strings with counts >= 10 and empty strings.",
        "files": {
            "rle.py": '''"""Run-length encoding for alphabetic strings."""


def encode(text: str) -> str:
    if not text:
        return ""
    out = []
    count = 1
    for i in range(1, len(text)):
        if text[i] == text[i - 1]:
            count += 1
        else:
            out.append(f"{text[i - 1]}{count}")
            count = 1
    # BUG 1: forgets to flush the final run!
    return "".join(out)


def decode(encoded: str) -> str:
    if not encoded:
        return ""
    # BUG 2: assumes single-digit counts (fails on "a12b3")
    out = []
    for i in range(0, len(encoded), 2):
        out.append(encoded[i] * int(encoded[i + 1]))
    return "".join(out)
''',
            "test_rle.py": '''from rle import decode, encode


def test_encode_basic():
    assert encode("aaabbc") == "a3b2c1"
    assert encode("z") == "z1"
    assert encode("") == ""


def test_decode_multi_digit():
    assert decode("a12b3") == "a" * 12 + "b" * 3
    assert decode("") == ""


def test_round_trip():
    sample = "x" * 15 + "y" * 2 + "z" * 11
    assert decode(encode(sample)) == sample
''',
        },
    },
    {
        "id": "task_18_matrix_rotate",
        "title": "Fix 90-degree clockwise matrix rotation without mutating input",
        "category": "algorithms",
        "source_file": "matrix.py",
        "test_file": "test_matrix.py",
        "prompt": "Fix matrix.py so rotate_cw rotates rectangular and square matrices 90 degrees clockwise without mutating input.",
        "files": {
            "matrix.py": '''"""2D matrix rotation utility."""


def rotate_cw(matrix: list[list[int]]) -> list[list[int]]:
    if not matrix or not matrix[0]:
        return []
    # BUG: rotates counter-clockwise and fails on rectangular matrices
    n = len(matrix)
    return [[matrix[j][n - 1 - i] for j in range(n)] for i in range(n)]
''',
            "test_matrix.py": '''from matrix import rotate_cw


def test_square_matrix():
    src = [[1, 2, 3], [4, 5, 6], [7, 8, 9]]
    assert rotate_cw(src) == [[7, 4, 1], [8, 5, 2], [9, 6, 3]]
    assert src == [[1, 2, 3], [4, 5, 6], [7, 8, 9]]


def test_rectangular_matrix():
    src = [[1, 2, 3], [4, 5, 6]]
    assert rotate_cw(src) == [[4, 1], [5, 2], [6, 3]]


def test_empty():
    assert rotate_cw([]) == []
''',
        },
    },
    {
        "id": "task_19_cli_flags",
        "title": "Fix lightweight CLI flag parser for --key=value and boolean flags",
        "category": "parsing",
        "source_file": "flag_parser.py",
        "test_file": "test_flag_parser.py",
        "prompt": "Fix flag_parser.py to parse --key value, --key=value, boolean flags, and positional args.",
        "files": {
            "flag_parser.py": '''"""Minimal CLI argv parser."""


def parse_flags(argv: list[str]) -> tuple[dict, list[str]]:
    flags: dict = {}
    positionals: list[str] = []
    i = 0
    while i < len(argv):
        tok = argv[i]
        if tok.startswith("--"):
            # BUG 1: ignores `--key=value` syntax
            # BUG 2: crashes or eats next flag when a boolean flag has no value
            key = tok[2:]
            flags[key] = argv[i + 1]
            i += 2
        else:
            positionals.append(tok)
            i += 1
    return flags, positionals
''',
            "test_flag_parser.py": '''from flag_parser import parse_flags


def test_equals_and_space_flags():
    flags, pos = parse_flags(["--model=qwen", "--steps", "5", "run.py"])
    assert flags == {"model": "qwen", "steps": "5"}
    assert pos == ["run.py"]


def test_boolean_flags():
    flags, pos = parse_flags(["--verbose", "--dry-run", "--out", "a.json"])
    assert flags == {"verbose": True, "dry-run": True, "out": "a.json"}
    assert pos == []


def test_trailing_boolean_flag():
    flags, pos = parse_flags(["input.txt", "--force"])
    assert flags == {"force": True}
    assert pos == ["input.txt"]
''',
        },
    },
    {
        "id": "task_20_noisy_traceback",
        "title": "Fix multi-step validation pipeline (verbose pytest traceback stress test)",
        "category": "multi_file",
        "source_file": "pipeline.py",
        "test_file": "test_pipeline.py",
        "prompt": "Fix pipeline.py so record normalization, deduplication, and scoring pass all tests in test_pipeline.py.",
        "files": {
            "pipeline.py": '''"""Multi-step record validation and scoring pipeline."""


def normalize_record(rec: dict) -> dict:
    return {
        "id": str(rec["id"]).strip(),
        "email": str(rec.get("email", "")).strip(),  # BUG 1: not lowercased
        "score": float(rec.get("score", 0)),
    }


def deduplicate(records: list[dict]) -> list[dict]:
    # BUG 2: keeps FIRST record instead of highest-score record for duplicate IDs
    seen = set()
    out = []
    for r in records:
        if r["id"] not in seen:
            seen.add(r["id"])
            out.append(r)
    return out


def run_pipeline(raw_records: list[dict], min_score: float = 0.0) -> list[dict]:
    norm = [normalize_record(r) for r in raw_records]
    deduped = deduplicate(norm)
    # BUG 3: sorts ascending instead of descending by score
    filtered = [r for r in deduped if r["score"] >= min_score]
    return sorted(filtered, key=lambda r: (r["score"], r["id"]))
''',
            "test_pipeline.py": '''from pipeline import run_pipeline


def _big_fixture_rows():
    # Intentionally large realistic batch so failures generate long pytest diffs
    # that expose blind 900-char head-truncation in baseline harnesses.
    rows = [{"id": f"item_{i:03d}", "email": f"User{i}@Example.COM", "score": float(i % 10)} for i in range(40)]
    rows.append({"id": "item_005", "email": "USER5@example.com ", "score": 99.5})
    return rows


def test_email_normalized_and_highest_duplicate_kept():
    res = run_pipeline(_big_fixture_rows(), min_score=5.0)
    top = res[0]
    assert top["id"] == "item_005"
    assert top["email"] == "user5@example.com"
    assert top["score"] == 99.5


def test_descending_score_order():
    raw = [
        {"id": "a", "email": "A@X.com", "score": 10},
        {"id": "b", "email": "B@X.com", "score": 30},
        {"id": "c", "email": "C@X.com", "score": 20},
    ]
    res = run_pipeline(raw, min_score=15)
    assert [r["id"] for r in res] == ["b", "c"]
    assert [r["email"] for r in res] == ["b@x.com", "c@x.com"]
''',
        },
    },
]


def build_all(output_root: Path | None = None) -> list[Path]:
    root = output_root or (Path(__file__).resolve().parent / "tasks")
    root.mkdir(parents=True, exist_ok=True)
    created: list[Path] = []
    for task in TASKS:
        task_dir = root / task["id"]
        task_dir.mkdir(parents=True, exist_ok=True)
        meta = {
            "id": task["id"],
            "title": task["title"],
            "category": task["category"],
            "source_file": task["source_file"],
            "test_file": task["test_file"],
            "prompt": task["prompt"],
        }
        (task_dir / "task.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        for filename, content in task["files"].items():
            (task_dir / filename).write_text(content, encoding="utf-8")
        created.append(task_dir)
    return created


if __name__ == "__main__":
    paths = build_all()
    print(f"Materialized {len(paths)} benchmark tasks under {paths[0].parent}")
