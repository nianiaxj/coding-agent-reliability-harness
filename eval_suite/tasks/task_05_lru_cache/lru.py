"""Fixed-capacity Least Recently Used (LRU) cache."""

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
