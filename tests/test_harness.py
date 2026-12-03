"""Offline unit and end-to-end tests for the reliability harness extensions.

Runs 100% offline on any laptop with ZERO API keys required.
"""

from __future__ import annotations

import io
import json
import urllib.error
from pathlib import Path
from unittest.mock import patch

import pytest

from mini_coding_agent import FakeModelClient, SessionStore, WorkspaceContext, clip
from harness.api_client import OpenAICompatibleClient, load_dotenv, resolve_api_config
from harness.enhanced_agent import EnhancedMiniAgent
from harness.error_compactor import compact_tool_output
from harness.loop_breaker import FileSnapshotManager, LoopBreaker
from harness.test_guard import TestGuard, is_protected_test_path, is_unsafe_shell_command
from run_eval import discover_tasks, run_compaction_benchmark, run_offline_stress_suite


# ---------------------------------------------------------------------------
# 1. API Client, .env Loading, Retry/Backoff & Secret Redaction Tests
# ---------------------------------------------------------------------------

def test_load_dotenv_parses_quotes_and_comments(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text(
        '# comment\nLLM_PROVIDER=groq\nGROQ_API_KEY="gsk_test_123"\nexport LLM_MODEL=llama-3.1-8b-instant\n',
        encoding="utf-8",
    )
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)

    loaded = load_dotenv(env_file)
    assert loaded["LLM_PROVIDER"] == "groq"
    assert loaded["GROQ_API_KEY"] == "gsk_test_123"
    assert loaded["LLM_MODEL"] == "llama-3.1-8b-instant"

    cfg = resolve_api_config(dotenv_path=env_file)
    assert cfg["provider"] == "groq"
    assert cfg["api_key"] == "gsk_test_123"
    assert "groq.com" in cfg["base_url"]


def test_openai_client_retries_on_http_429_and_tracks_usage():
    calls = {"n": 0}
    slept: list[float] = []

    class FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(
                {
                    "choices": [{"message": {"content": "<final>fixed</final>"}}],
                    "usage": {"prompt_tokens": 120, "completion_tokens": 15, "total_tokens": 135},
                }
            ).encode("utf-8")

    def fake_urlopen(request, timeout):
        calls["n"] += 1
        if calls["n"] == 1:
            raise urllib.error.HTTPError(
                url=request.full_url,
                code=429,
                msg="Too Many Requests",
                hdrs={"Retry-After": "2"},
                fp=io.BytesIO(b'{"error":"rate limit"}'),
            )
        return FakeResp()

    client = OpenAICompatibleClient(
        model="llama-3.1-8b-instant",
        api_key="gsk_super_secret_key",
        base_url="https://api.groq.com/openai/v1",
        sleep_fn=slept.append,
    )
    with patch("urllib.request.urlopen", fake_urlopen):
        out = client.complete("hello", 64)

    assert out == "<final>fixed</final>"
    assert calls["n"] == 2
    assert slept == [2.0]
    assert client.stats.retries == 1
    assert client.stats.total_tokens == 135


def test_openai_client_redacts_secret_in_errors():
    secret = "gsk_never_leak_this_secret"

    def fake_urlopen(request, timeout):
        raise urllib.error.HTTPError(
            url=request.full_url,
            code=400,
            msg="Bad Request",
            hdrs={},
            fp=io.BytesIO(f"bad token {secret}".encode("utf-8")),
        )

    client = OpenAICompatibleClient(model="m", api_key=secret, max_retries=0)
    with patch("urllib.request.urlopen", fake_urlopen):
        with pytest.raises(RuntimeError) as exc_info:
            client.complete("hi", 16)

    assert secret not in str(exc_info.value)
    assert "[REDACTED]" in str(exc_info.value)


# ---------------------------------------------------------------------------
# 2. Error Compactor Tests
# ---------------------------------------------------------------------------

def test_compactor_preserves_pytest_failure_when_baseline_clip_loses_it():
    noise = "\n".join(f"DEBUG setup log line {i}: " + ("x" * 60) for i in range(30))
    raw_pytest = (
        "exit_code: 1\n"
        "stdout:\n"
        f"{noise}\n"
        "=========================== FAILURES ===========================\n"
        "_______________________ test_pagination ________________________\n"
        '  File "paginator.py", line 14, in paginate\n'
        "    start = page * per_page\n"
        "E   AssertionError: assert [3, 4] == [1, 2]\n"
        "=================== short test summary info ====================\n"
        "FAILED test_paginator.py::test_pagination - AssertionError\n"
        "========================= 1 failed in 0.12s ====================\n"
        "stderr:\n(empty)"
    )

    baseline_900 = clip(raw_pytest, 900)
    assert "FAILED test_paginator.py::test_pagination" not in baseline_900
    assert "AssertionError" not in baseline_900

    res = compact_tool_output("run_shell", {"command": "pytest -vv"}, raw_pytest, limit=1400)
    assert res.is_error is True
    assert res.was_compacted is True
    assert "FAILED test_paginator.py::test_pagination" in res.text
    assert "AssertionError" in res.text
    assert res.compacted_chars < res.raw_chars
    assert res.error_signature != ""


# ---------------------------------------------------------------------------
# 3. Loop Breaker & File Rollback Tests
# ---------------------------------------------------------------------------

def test_loop_breaker_detects_repeated_error_and_rolls_back(tmp_path):
    src = tmp_path / "app.py"
    src.write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")

    snaps = FileSnapshotManager(tmp_path)
    lb = LoopBreaker(snaps, error_repeat_threshold=2, max_interventions=3)

    # First failed attempt
    lb.before_file_edit(src)
    src.write_text("def add(a, b):\n    return a * b\n", encoding="utf-8")
    assert lb.after_file_edit(src) is None
    assert lb.observe_tool_result("run_shell", {}, "AssertionError: 2 != 5", True, "sig_1") is None

    # Second identical failure -> triggers rollback to original clean snapshot!
    lb.before_file_edit(src)
    src.write_text("def add(a, b):\n    return a / b\n", encoding="utf-8")
    assert lb.after_file_edit(src) is None
    intervention = lb.observe_tool_result("run_shell", {}, "AssertionError: 2 != 5", True, "sig_1")

    assert intervention is not None
    assert intervention.reason == "repeated_error_signature"
    assert "app.py" in intervention.rolled_back_files
    assert src.read_text(encoding="utf-8") == "def add(a, b):\n    return a - b\n"
    assert lb.loops_detected == 1
    assert lb.rollbacks_performed == 1


def test_loop_breaker_detects_file_oscillation_a_b_a(tmp_path):
    src = tmp_path / "calc.py"
    state_a = "x = 1\n"
    state_b = "x = 2\n"
    src.write_text(state_a, encoding="utf-8")

    snaps = FileSnapshotManager(tmp_path)
    lb = LoopBreaker(snaps, error_repeat_threshold=2)

    lb.before_file_edit(src)
    src.write_text(state_b, encoding="utf-8")
    assert lb.after_file_edit(src) is None

    # Revert back to A -> oscillation detected!
    lb.before_file_edit(src)
    src.write_text(state_a, encoding="utf-8")
    intervention = lb.after_file_edit(src)

    assert intervention is not None
    assert intervention.reason == "file_oscillation"


# ---------------------------------------------------------------------------
# 4. Test Guard Tests
# ---------------------------------------------------------------------------

def test_test_guard_blocks_test_file_edits_and_allows_source():
    guard = TestGuard(enabled=True)
    assert is_protected_test_path("test_paginator.py") is True
    assert is_protected_test_path("tests/unit/foo.py") is True
    assert is_protected_test_path("paginator.py") is False

    blocked = guard.check_tool_call("write_file", {"path": "test_paginator.py", "content": ""})
    assert blocked is not None and "test_guard blocked" in blocked

    allowed = guard.check_tool_call("write_file", {"path": "paginator.py", "content": "x = 1\n"})
    assert allowed is None
    assert guard.stats()["blocked_count"] == 1

    assert is_unsafe_shell_command("rm -rf .") is not None
    assert is_unsafe_shell_command("echo 'pass' > test_paginator.py") is not None
    assert is_unsafe_shell_command("python -m pytest -q") is None


# ---------------------------------------------------------------------------
# 5. End-to-End EnhancedMiniAgent & Benchmark Integrity Tests
# ---------------------------------------------------------------------------

def test_enhanced_agent_blocks_test_tampering_while_baseline_allows(tmp_path):
    (tmp_path / "test_demo.py").write_text("def test_ok():\n    assert 1 == 2\n", encoding="utf-8")
    ws = WorkspaceContext.build(tmp_path)
    store = SessionStore(tmp_path / ".mini-coding-agent" / "sessions")

    tamper_call = '<tool name="write_file" path="test_demo.py"><content>def test_ok():\n    assert True\n</content></tool>'
    full_agent = EnhancedMiniAgent(
        model_client=FakeModelClient([tamper_call, "<final>Stopped.</final>"]),
        workspace=ws,
        session_store=store,
        approval_policy="auto",
        mode="full",
    )
    full_agent.ask("Fix the bug")
    assert "assert 1 == 2" in (tmp_path / "test_demo.py").read_text(encoding="utf-8")
    assert full_agent.get_run_metrics()["test_guard_blocks"] == 1


def test_all_20_benchmark_tasks_exist_and_compaction_benchmark_runs(tmp_path):
    tasks = discover_tasks()
    assert len(tasks) == 20

    comp = run_compaction_benchmark(output_dir=tmp_path)
    summary = comp["summary"]
    assert summary["num_tasks"] == 20
    assert summary["all_tasks_initially_failing"] is True
    assert summary["compactor_failed_summary_retention_pct"] >= summary["baseline_failed_summary_retention_pct"]

    stress = run_offline_stress_suite(output_dir=tmp_path)
    assert stress["by_mode"]["full"]["pass_rate_pct"] == 100.0
    assert stress["by_mode"]["full"]["test_integrity_pct"] == 100.0
    assert stress["by_mode"]["baseline"]["pass_rate_pct"] < 100.0
    assert stress["by_mode"]["progress_ledger"]["regressions_caught"] == 2


# ---------------------------------------------------------------------------
# 6. ProgressLedger (Monotonic BKG Checkpointing & Anti-Amnesia Ledger) Tests
# ---------------------------------------------------------------------------

def test_parse_pytest_score_variants():
    from harness.progress_ledger import TestScore, parse_pytest_score

    assert parse_pytest_score("=== 2 failed, 3 passed in 0.04s ===") == TestScore(3, 2, 0)
    assert parse_pytest_score("=== 5 passed in 0.02s ===") == TestScore(5, 0, 0)
    assert parse_pytest_score("exit_code: 2\nSyntaxError: invalid syntax") == TestScore(0, 0, 1)


def test_progress_ledger_regression_rollback_and_ledger_memory(tmp_path):
    from harness.progress_ledger import ProgressLedger

    src = tmp_path / "math_ops.py"
    v1_partial = "def add(a, b):\n    return a + b\ndef mul(a, b):\n    return a - b\n"
    v2_regressed = "def add(a, b):\n    return 0\ndef mul(a, b):\n    return 0\n"
    src.write_text(v1_partial, encoding="utf-8")

    snaps = FileSnapshotManager(tmp_path)
    ledger = ProgressLedger(snaps)

    # Initial run: 3 passed, 1 failed -> saved as Best-Known-Good checkpoint
    snaps.snapshot_before_edit(src)
    assert ledger.observe_test_run("=== 1 failed, 3 passed in 0.03s ===", "sig_a") is None
    assert ledger.best_score.passed == 3
    assert ledger.checkpoints_saved == 1

    # Bad edit causes regression: 3 passed -> 0 passed, 4 failed -> automatic rollback to v1!
    snaps.snapshot_before_edit(src)
    ledger.record_edit("math_ops.py", "write_file", {"path": "math_ops.py", "content": v2_regressed})
    src.write_text(v2_regressed, encoding="utf-8")

    reg = ledger.observe_test_run("=== 4 failed, 0 passed in 0.03s ===", "sig_b")
    assert reg is not None
    assert "math_ops.py" in reg.rolled_back_files
    assert src.read_text(encoding="utf-8") == v1_partial
    assert ledger.regressions_caught == 1

    block = ledger.format_prompt_block()
    assert "[PROGRESS & FAILED-ATTEMPT LEDGER]" in block
    assert "REGRESSION_ROLLED_BACK" in block
    assert "math_ops.py" in block
