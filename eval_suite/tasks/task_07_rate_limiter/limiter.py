"""Sliding-window rate limiter using injected clock timestamps."""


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
