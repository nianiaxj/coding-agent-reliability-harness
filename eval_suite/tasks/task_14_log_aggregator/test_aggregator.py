from aggregator import summarize_logs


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
