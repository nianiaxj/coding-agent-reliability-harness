from semver import compare_versions, sort_versions


def test_numeric_minor_and_patch():
    assert compare_versions("1.10.0", "1.2.0") == 1
    assert compare_versions("1.2.9", "1.2.10") == -1
    assert compare_versions("2.0.0", "2.0.0") == 0


def test_prerelease_lower_than_release():
    assert compare_versions("1.0.0-alpha.1", "1.0.0") == -1
    assert compare_versions("1.0.0", "1.0.0-beta") == 1
    assert compare_versions("1.0.0-alpha.2", "1.0.0-alpha.10") == -1


def test_sort_versions():
    raw = ["1.10.0", "1.2.0", "1.0.0", "1.0.0-rc.1", "1.2.1"]
    assert sort_versions(raw) == ["1.0.0-rc.1", "1.0.0", "1.2.0", "1.2.1", "1.10.0"]
