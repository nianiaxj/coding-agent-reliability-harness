from flattener import flatten_json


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
