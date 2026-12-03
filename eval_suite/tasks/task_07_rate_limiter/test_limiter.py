from limiter import SlidingWindowLimiter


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
