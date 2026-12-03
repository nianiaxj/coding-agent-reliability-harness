"""Multi-step record validation and scoring pipeline."""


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
