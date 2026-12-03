from pipeline import run_pipeline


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
