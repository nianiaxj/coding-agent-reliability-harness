from config_merge import deep_merge, get_path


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
