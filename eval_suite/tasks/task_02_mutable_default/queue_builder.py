"""Build isolated job batches with default tags."""


def create_job(name: str, tags: list[str] = [], metadata: dict = {}) -> dict:
    # BUG: mutable default arguments leak across calls
    tags.append("queued")
    metadata["job_name"] = name
    return {"name": name, "tags": tags, "metadata": metadata}


def batch_create(names: list[str]) -> list[dict]:
    return [create_job(n) for n in names]
