from queue_builder import batch_create, create_job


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
