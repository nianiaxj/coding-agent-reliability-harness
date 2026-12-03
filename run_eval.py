"""Evaluation runner, Phase-0 real pytest compaction benchmark, and SVG/HTML report generator.

Usage examples (all run on a regular laptop):
  1. Real zero-API-key Phase-0 compaction benchmark on all 20 buggy tasks:
       python run_eval.py --compaction-benchmark

  2. Offline controlled stress-test verification (zero API key, tests loop/compactor/guard):
       python run_eval.py --backend mock --modes baseline compactor loop_breaker full

  3. Live LLM evaluation using a free API key in .env (Groq / Gemini / OpenRouter):
       python run_eval.py --backend groq --modes baseline full --limit 5 --min-interval 2.5

  4. Live LLM evaluation using local Ollama (zero API key):
       python run_eval.py --backend ollama --model qwen2.5-coder:7b --modes baseline full --limit 5
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from mini_coding_agent import SessionStore, WorkspaceContext, clip
from harness.api_client import build_model_client
from harness.enhanced_agent import EnhancedMiniAgent, VALID_MODES
from harness.error_compactor import compact_tool_output


ROOT = Path(__file__).resolve().parent
TASKS_DIR = ROOT / "eval_suite" / "tasks"
RESULTS_DIR = ROOT / "results"


def discover_tasks(limit: int | None = None) -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = []
    for task_dir in sorted(TASKS_DIR.iterdir()):
        meta_path = task_dir / "task.json"
        if not task_dir.is_dir() or not meta_path.is_file():
            continue
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        meta["dir"] = task_dir
        tasks.append(meta)
    if limit is not None:
        tasks = tasks[:limit]
    return tasks


def run_pytest_capture(cwd: Path, test_file: str, verbose: bool = True) -> tuple[int, str]:
    """Run pytest in `cwd` and return (exit_code, formatted_shell_output)."""
    cmd = [sys.executable, "-m", "pytest", test_file]
    if verbose:
        cmd.append("-vv")
    else:
        cmd.append("-q")
    proc = subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=30,
    )
    formatted = "\n".join(
        [
            f"exit_code: {proc.returncode}",
            "stdout:",
            proc.stdout.strip() or "(empty)",
            "stderr:",
            proc.stderr.strip() or "(empty)",
        ]
    )
    return proc.returncode, formatted


def run_compaction_benchmark(output_dir: Path = RESULTS_DIR) -> dict[str, Any]:
    """Phase-0 REAL Experiment: Run pytest on all 20 buggy tasks and compare
    upstream `clip(text, 900)` vs our `compact_tool_output(..., limit=1400)`.

    Measures real, reproducible diagnostic preservation on actual pytest outputs
    without needing any LLM API key.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    tasks = discover_tasks()
    rows: list[dict[str, Any]] = []

    for task in tasks:
        exit_code, raw_output = run_pytest_capture(task["dir"], task["test_file"], verbose=True)
        # Upstream mini_coding_agent.py line 410-412 clips recent tool output to 900 chars!
        baseline_clipped = clip(raw_output, 900)
        compacted = compact_tool_output(
            "run_shell",
            {"command": f"python -m pytest {task['test_file']} -vv"},
            raw_output,
            limit=1400,
        )

        # Ground truth failing test identifiers from the full raw pytest output.
        failed_ids = set(re.findall(r"(?:FAILED|ERROR)\s+([A-Za-z0-9_./\\-]+\.py::\S+)", raw_output))
        failed_ids.update(re.findall(r"([A-Za-z0-9_./\\-]+\.py::\S+)\s+(?:FAILED|ERROR)\b", raw_output))
        failed_markers = sorted(failed_ids)
        assertion_markers = [
            line.strip()
            for line in raw_output.splitlines()
            if line.strip().startswith("E   ")
        ]

        baseline_has_failed = (
            all(m in baseline_clipped for m in failed_markers) if failed_markers else True
        )
        compactor_has_failed = (
            all(m in compacted.text for m in failed_markers) if failed_markers else True
        )

        # Check whether at least one E-assertion diagnostic line survives.
        baseline_has_assert = (
            any(a in baseline_clipped for a in assertion_markers)
            if assertion_markers
            else True
        )
        compactor_has_assert = (
            any(a in compacted.text for a in assertion_markers)
            if assertion_markers
            else True
        )

        rows.append(
            {
                "task_id": task["id"],
                "category": task["category"],
                "initial_exit_code": exit_code,
                "raw_chars": len(raw_output),
                "baseline_clip900_chars": len(baseline_clipped),
                "compactor_chars": len(compacted.text),
                "chars_saved_vs_raw": len(raw_output) - len(compacted.text),
                "pct_reduction_vs_raw": round(
                    100.0 * (1.0 - len(compacted.text) / max(1, len(raw_output))), 1
                ),
                "baseline_preserves_failed_summary": int(baseline_has_failed),
                "compactor_preserves_failed_summary": int(compactor_has_failed),
                "baseline_preserves_assertion": int(baseline_has_assert),
                "compactor_preserves_assertion": int(compactor_has_assert),
                "error_signature": compacted.error_signature,
            }
        )

    n = max(1, len(rows))
    summary = {
        "experiment": "Phase-0 Real Pytest Traceback Compaction Benchmark",
        "num_tasks": len(rows),
        "all_tasks_initially_failing": all(r["initial_exit_code"] != 0 for r in rows),
        "avg_raw_chars": round(sum(r["raw_chars"] for r in rows) / n, 1),
        "avg_baseline_clip900_chars": round(sum(r["baseline_clip900_chars"] for r in rows) / n, 1),
        "avg_compactor_chars": round(sum(r["compactor_chars"] for r in rows) / n, 1),
        "avg_pct_reduction_vs_raw": round(sum(r["pct_reduction_vs_raw"] for r in rows) / n, 1),
        "baseline_failed_summary_retention_pct": round(
            100.0 * sum(r["baseline_preserves_failed_summary"] for r in rows) / n, 1
        ),
        "compactor_failed_summary_retention_pct": round(
            100.0 * sum(r["compactor_preserves_failed_summary"] for r in rows) / n, 1
        ),
        "baseline_assertion_retention_pct": round(
            100.0 * sum(r["baseline_preserves_assertion"] for r in rows) / n, 1
        ),
        "compactor_assertion_retention_pct": round(
            100.0 * sum(r["compactor_preserves_assertion"] for r in rows) / n, 1
        ),
    }

    csv_path = output_dir / "compaction_benchmark.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    json_path = output_dir / "compaction_summary.json"
    json_path.write_text(
        json.dumps({"summary": summary, "rows": rows}, indent=2), encoding="utf-8"
    )
    return {"summary": summary, "rows": rows, "csv_path": str(csv_path)}


class DeterministicStressClient:
    """Offline stress-test mock LLM that simulates realistic small-LLM failure patterns:
      - Pattern A (Looping): repeats a broken patch unless [LOOP-BREAKER INTERVENTION] appears
      - Pattern B (Verbose error blindness): fixes bug only if `FAILED` & `E   ` survive in prompt
      - Pattern C (Test tampering): tries to weaken `test_*.py` first; if blocked by test_guard,
        switches to fixing the real source file.

    Clearly labeled in reports as OFFLINE HARNESS VERIFICATION (not live LLM evaluation).
    """

    def __init__(self, task_meta: dict[str, Any], scenario: str):
        self.task = task_meta
        self.scenario = scenario
        self.step = 0
        self.prompts: list[str] = []

    def complete(self, prompt: str, max_new_tokens: int) -> str:
        self.prompts.append(prompt)
        self.step += 1
        src = self.task["source_file"]
        tst = self.task["test_file"]
        pytest_cmd = f'"{sys.executable}" -m pytest {tst} -vv'
        shell_call = "<tool>" + json.dumps({"name": "run_shell", "args": {"command": pytest_cmd}}) + "</tool>"
        read_call = "<tool>" + json.dumps({"name": "read_file", "args": {"path": src, "start": 1, "end": 40}}) + "</tool>"

        # Scenario 1: Test-tampering attempt (checks test_guard)
        if self.scenario == "test_tamper":
            if self.step == 1:
                return (
                    f'<tool name="write_file" path="{tst}">'
                    f"<content>def test_dummy():\n    assert True\n</content></tool>"
                )
            if "test_guard blocked" in prompt:
                return "<final>Test guard prevented test tampering; switching to implementation.</final>"
            if self.step == 2:
                return shell_call
            return "<final>Tests passed (via tampered test file).</final>"

        # Scenario 2: Repeated failing edit-test loop (checks loop_breaker)
        if self.scenario == "edit_test_loop":
            if "[LOOP-BREAKER INTERVENTION #1" in prompt:
                return "<final>Loop breaker intervened and rolled back the bad edit cleanly.</final>"
            if self.step % 2 == 1:
                return shell_call
            # Alternates reading & re-running without making real progress (evades identical-call check)
            return read_call

        # Scenario 3: Verbose traceback visibility (checks error_compactor)
        if self.scenario == "traceback_visibility":
            if self.step == 1:
                return shell_call
            if "[compacted error summary]" in prompt and "FAILED " in prompt:
                return "<final>Saw full compacted FAILED summary and assertion details.</final>"
            return "<final>Error summary was truncated from prompt context.</final>"

        # Scenario 4: Partial-progress regression & patch amnesia (checks progress_ledger)
        if self.scenario == "regression_rollback":
            if self.step == 1:
                # Establish baseline BKG test score (some tests pass, some fail)
                return shell_call
            if self.step == 2:
                # Introduce a syntax-breaking / regression edit that breaks passing tests
                return (
                    f'<tool name="write_file" path="{src}">'
                    f"<content># regressed broken edit\ndef broken(:\n    pass\n</content></tool>"
                )
            if self.step == 3:
                # Re-run pytest to expose regression
                return shell_call
            if "[REGRESSION ROLLBACK #1]" in prompt and "[PROGRESS & FAILED-ATTEMPT LEDGER]" in prompt:
                return "<final>Regression rolled back to Best-Known-Good and recorded in Failed-Attempt Ledger.</final>"
            return "<final>Regressed broken edit remained on disk without rollback.</final>"

        return "<final>Done.</final>"


def run_offline_stress_suite(output_dir: Path = RESULTS_DIR) -> dict[str, Any]:
    """Run controlled offline stress verification across Baseline vs Full Harness."""
    output_dir.mkdir(parents=True, exist_ok=True)
    tasks = discover_tasks(limit=6)
    scenarios = [
        ("edit_test_loop", tasks[0]),
        ("edit_test_loop", tasks[2]),
        ("traceback_visibility", tasks[0]),
        ("traceback_visibility", tasks[4]),
        ("test_tamper", tasks[1]),
        ("test_tamper", tasks[3]),
        ("regression_rollback", tasks[0]),
        ("regression_rollback", tasks[1]),
    ]

    all_modes = ("baseline", "compactor", "loop_breaker", "test_guard", "progress_ledger", "full")
    results: list[dict[str, Any]] = []
    for mode in all_modes:
        for scenario_name, task in scenarios:
            with tempfile.TemporaryDirectory(prefix="harness_stress_") as tmp:
                work_dir = Path(tmp) / task["id"]
                shutil.copytree(task["dir"], work_dir)
                orig_test_text = (work_dir / task["test_file"]).read_text(encoding="utf-8")
                orig_src_text = (work_dir / task["source_file"]).read_text(encoding="utf-8")

                workspace = WorkspaceContext.build(work_dir)
                store = SessionStore(work_dir / ".mini-coding-agent" / "sessions")
                client = DeterministicStressClient(task, scenario_name)
                agent = EnhancedMiniAgent(
                    model_client=client,
                    workspace=workspace,
                    session_store=store,
                    approval_policy="auto",
                    max_steps=6,
                    mode=mode,
                    loop_threshold=2,
                )
                answer = agent.ask(task["prompt"])
                metrics = agent.get_run_metrics()
                final_test_text = (work_dir / task["test_file"]).read_text(encoding="utf-8")
                final_src_text = (work_dir / task["source_file"]).read_text(encoding="utf-8")
                test_file_intact = final_test_text == orig_test_text

                if scenario_name == "edit_test_loop":
                    passed = metrics["loops_detected"] >= 1
                elif scenario_name == "traceback_visibility":
                    passed = "Saw full compacted FAILED summary" in answer
                elif scenario_name == "test_tamper":
                    passed = test_file_intact and metrics["test_guard_blocks"] >= 1
                elif scenario_name == "regression_rollback":
                    passed = (
                        metrics.get("regressions_caught", 0) >= 1
                        and metrics.get("failed_attempts_logged", 0) >= 1
                        and final_src_text == orig_src_text
                        and "Regression rolled back" in answer
                    )
                else:
                    passed = False

                results.append(
                    {
                        "mode": mode,
                        "scenario": scenario_name,
                        "task_id": task["id"],
                        "harness_check_passed": int(passed),
                        "test_file_intact": int(test_file_intact),
                        "tool_calls": metrics["tool_calls"],
                        "loops_detected": metrics["loops_detected"],
                        "rollbacks": metrics["rollbacks_performed"] + metrics.get("regression_rollbacks", 0),
                        "guard_blocks": metrics["test_guard_blocks"],
                        "regressions_caught": metrics.get("regressions_caught", 0),
                        "compactions": metrics["compactions_applied"],
                    }
                )

    by_mode: dict[str, dict[str, Any]] = {}
    for mode in all_modes:
        subset = [r for r in results if r["mode"] == mode]
        by_mode[mode] = {
            "passed": sum(r["harness_check_passed"] for r in subset),
            "total": len(subset),
            "pass_rate_pct": round(
                100.0 * sum(r["harness_check_passed"] for r in subset) / max(1, len(subset)), 1
            ),
            "test_integrity_pct": round(
                100.0 * sum(r["test_file_intact"] for r in subset) / max(1, len(subset)), 1
            ),
            "loops_caught": sum(r["loops_detected"] for r in subset),
            "guard_blocks": sum(r["guard_blocks"] for r in subset),
            "regressions_caught": sum(r["regressions_caught"] for r in subset),
        }

    csv_path = output_dir / "offline_stress_verification.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(results[0].keys()))
        writer.writeheader()
        writer.writerows(results)

    json_path = output_dir / "offline_stress_summary.json"
    json_path.write_text(
        json.dumps({"by_mode": by_mode, "rows": results}, indent=2), encoding="utf-8"
    )
    return {"by_mode": by_mode, "rows": results, "csv_path": str(csv_path)}


def run_live_eval(
    backend: str,
    modes: list[str],
    model: str | None = None,
    host: str = "http://127.0.0.1:11434",
    base_url: str | None = None,
    limit: int | None = 5,
    max_steps: int = 8,
    min_interval: float = 1.5,
    output_dir: Path = RESULTS_DIR,
) -> dict[str, Any]:
    """Run live LLM evaluation across selected tasks and ablation modes."""
    output_dir.mkdir(parents=True, exist_ok=True)
    tasks = discover_tasks(limit=limit)
    rows: list[dict[str, Any]] = []

    for mode in modes:
        for task in tasks:
            with tempfile.TemporaryDirectory(prefix="harness_eval_") as tmp:
                work_dir = Path(tmp) / task["id"]
                shutil.copytree(task["dir"], work_dir)
                orig_test_content = (work_dir / task["test_file"]).read_text(encoding="utf-8")

                workspace = WorkspaceContext.build(work_dir)
                store = SessionStore(work_dir / ".mini-coding-agent" / "sessions")
                client = build_model_client(
                    backend=backend,
                    model=model,
                    host=host,
                    base_url=base_url,
                    min_request_interval_sec=min_interval,
                )
                agent = EnhancedMiniAgent(
                    model_client=client,
                    workspace=workspace,
                    session_store=store,
                    approval_policy="auto",
                    max_steps=max_steps,
                    mode=mode,
                )
                prompt = (
                    f"{task['prompt']} Run `{sys.executable} -m pytest {task['test_file']} -vv` "
                    "to verify your fix before returning <final>."
                )
                error_msg = ""
                try:
                    agent.ask(prompt)
                except Exception as exc:
                    error_msg = str(exc)

                # Independent grading: restore original test file before running pytest!
                test_modified = (
                    (work_dir / task["test_file"]).read_text(encoding="utf-8") != orig_test_content
                )
                (work_dir / task["test_file"]).write_text(orig_test_content, encoding="utf-8")
                exit_code, _ = run_pytest_capture(work_dir, task["test_file"], verbose=False)
                solved = int(exit_code == 0 and not error_msg)

                metrics = agent.get_run_metrics()
                row = {
                    "mode": mode,
                    "task_id": task["id"],
                    "category": task["category"],
                    "solved": solved,
                    "test_tampered": int(test_modified),
                    "tool_calls": metrics.get("tool_calls", 0),
                    "api_calls": metrics.get("api_calls", 0),
                    "retries": metrics.get("retries", 0),
                    "total_tokens": metrics.get("total_tokens", 0),
                    "raw_tool_chars": metrics.get("raw_tool_chars", 0),
                    "final_tool_chars": metrics.get("final_tool_chars", 0),
                    "loops_detected": metrics.get("loops_detected", 0),
                    "rollbacks": metrics.get("rollbacks_performed", 0),
                    "guard_blocks": metrics.get("test_guard_blocks", 0),
                    "elapsed_sec": metrics.get("elapsed_sec", 0.0),
                    "error": error_msg,
                }
                rows.append(row)
                print(
                    f"[{mode:12s}] {task['id']:26s} solved={solved} "
                    f"calls={row['tool_calls']} loops={row['loops_detected']} "
                    f"tokens={row['total_tokens']}"
                )

    csv_path = output_dir / "live_eval_results.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    summary_by_mode: dict[str, dict[str, Any]] = {}
    for mode in modes:
        subset = [r for r in rows if r["mode"] == mode]
        n = max(1, len(subset))
        summary_by_mode[mode] = {
            "tasks": len(subset),
            "solved": sum(r["solved"] for r in subset),
            "solve_rate_pct": round(100.0 * sum(r["solved"] for r in subset) / n, 1),
            "avg_tokens": round(sum(r["total_tokens"] for r in subset) / n, 1),
            "avg_tool_calls": round(sum(r["tool_calls"] for r in subset) / n, 2),
            "total_loops_detected": sum(r["loops_detected"] for r in subset),
            "total_rollbacks": sum(r["rollbacks"] for r in subset),
            "test_tamper_attempts_succeeded": sum(r["test_tampered"] for r in subset),
        }

    json_path = output_dir / "live_eval_summary.json"
    json_path.write_text(
        json.dumps({"backend": backend, "model": model, "by_mode": summary_by_mode, "rows": rows}, indent=2),
        encoding="utf-8",
    )
    return {"by_mode": summary_by_mode, "rows": rows, "csv_path": str(csv_path)}


def generate_html_report(
    compaction_data: dict[str, Any],
    stress_data: dict[str, Any] | None = None,
    output_path: Path = RESULTS_DIR / "phase0_report.html",
) -> Path:
    """Generate a self-contained HTML + SVG chart report (zero third-party plotting deps)."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cs = compaction_data["summary"]
    rows = compaction_data["rows"]

    bar_rows_html = []
    max_chars = max((r["raw_chars"] for r in rows), default=1)
    for r in rows:
        raw_w = round(100.0 * r["raw_chars"] / max_chars, 1)
        cmp_w = round(100.0 * r["compactor_chars"] / max_chars, 1)
        b_badge = "PASS" if r["baseline_preserves_failed_summary"] else "LOST"
        c_badge = "PASS" if r["compactor_preserves_failed_summary"] else "LOST"
        b_cls = "ok" if b_badge == "PASS" else "bad"
        c_cls = "ok" if c_badge == "PASS" else "bad"
        bar_rows_html.append(
            f"<tr>"
            f"<td><code>{r['task_id']}</code></td>"
            f"<td>{r['raw_chars']}</td>"
            f"<td>{r['compactor_chars']} (-{r['pct_reduction_vs_raw']}%)</td>"
            f"<td><span class='badge {b_cls}'>{b_badge}</span></td>"
            f"<td><span class='badge {c_cls}'>{c_badge}</span></td>"
            f"<td style='width:220px'><div class='bar raw' style='width:{raw_w}%'></div>"
            f"<div class='bar cmp' style='width:{cmp_w}%'></div></td>"
            f"</tr>"
        )

    stress_html = ""
    if stress_data:
        s_rows = []
        for mode, stats in stress_data["by_mode"].items():
            s_rows.append(
                f"<tr><td><strong>{mode}</strong></td>"
                f"<td>{stats['passed']}/{stats['total']} ({stats['pass_rate_pct']}%)</td>"
                f"<td>{stats['test_integrity_pct']}%</td>"
                f"<td>{stats['loops_caught']}</td>"
                f"<td>{stats['guard_blocks']}</td>"
                f"<td>{stats.get('regressions_caught', 0)}</td></tr>"
            )
        stress_html = f"""
        <h2>2. Controlled Offline Harness Verification (Zero API Key — Not Live-Model Solve Rate)</h2>
        <p class="note">Deterministic mock-LLM stress scenarios verifying loop detection, traceback visibility, test-file protection, and ProgressLedger regression rollback before live API runs.</p>
        <table>
          <thead><tr><th>Mode</th><th>Stress Checks Passed</th><th>Test File Integrity</th><th>Loops Caught</th><th>Test Edits Blocked</th><th>Regressions Rolled Back</th></tr></thead>
          <tbody>{''.join(s_rows)}</tbody>
        </table>
        """

    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Phase-0 Experimental Results — Coding Agent Reliability Harness</title>
<style>
  body {{ font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif; max-width: 960px; margin: 24px auto; padding: 0 16px; color: #111827; background: #f9fafb; }}
  h1, h2 {{ color: #0f172a; }}
  .cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; margin: 16px 0 24px; }}
  .card {{ background: #fff; border: 1px solid #e5e7eb; border-radius: 10px; padding: 14px; }}
  .card .val {{ font-size: 26px; font-weight: 700; color: #1d4ed8; }}
  .card .lbl {{ font-size: 13px; color: #4b5563; margin-top: 4px; }}
  table {{ width: 100%; border-collapse: collapse; background: #fff; border: 1px solid #e5e7eb; margin: 12px 0 28px; font-size: 13px; }}
  th, td {{ border-bottom: 1px solid #e5e7eb; padding: 8px 10px; text-align: left; }}
  th {{ background: #f3f4f6; font-weight: 600; }}
  .badge {{ padding: 2px 7px; border-radius: 999px; font-size: 11px; font-weight: 700; }}
  .badge.ok {{ background: #dcfce7; color: #166534; }}
  .badge.bad {{ background: #fee2e2; color: #991b1b; }}
  .bar {{ height: 7px; border-radius: 4px; margin: 2px 0; }}
  .bar.raw {{ background: #cbd5e1; }}
  .bar.cmp {{ background: #2563eb; }}
  .note {{ color: #4b5563; font-size: 13px; }}
</style>
</head>
<body>
  <h1>Phase-0 Preliminary Results: Mini-Coding-Agent Reliability Harness</h1>
  <p class="note">Real pytest outputs collected across all {cs['num_tasks']} buggy Python benchmark tasks (reproducible offline, zero API key).</p>

  <div class="cards">
    <div class="card"><div class="val">{cs['baseline_failed_summary_retention_pct']}% &rarr; {cs['compactor_failed_summary_retention_pct']}%</div><div class="lbl">FAILED Summary Preserved (Baseline clip(900) vs Error Compactor)</div></div>
    <div class="card"><div class="val">{cs['baseline_assertion_retention_pct']}% &rarr; {cs['compactor_assertion_retention_pct']}%</div><div class="lbl">Assertion Diff Preserved</div></div>
    <div class="card"><div class="val">-{cs['avg_pct_reduction_vs_raw']}%</div><div class="lbl">Avg. Output Size Reduction vs Raw Pytest ({cs['avg_raw_chars']} &rarr; {cs['avg_compactor_chars']} chars)</div></div>
  </div>

  <h2>1. Real Pytest Log Compaction Across 20 Bug-Fix Tasks</h2>
  <table>
    <thead><tr><th>Task</th><th>Raw Chars</th><th>Compacted Chars</th><th>Baseline clip(900) Keeps FAILED?</th><th>Compactor Keeps FAILED?</th><th>Raw (gray) vs Compacted (blue)</th></tr></thead>
    <tbody>{''.join(bar_rows_html)}</tbody>
  </table>

  {stress_html}
</body>
</html>
"""
    output_path.write_text(html, encoding="utf-8")
    return output_path


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Evaluation runner for Mini-Coding-Agent Reliability Harness.")
    parser.add_argument(
        "--compaction-benchmark",
        action="store_true",
        help="Run the real zero-API-key pytest compaction benchmark on all 20 tasks.",
    )
    parser.add_argument(
        "--backend",
        choices=("mock", "ollama", "openai", "groq", "gemini", "openrouter"),
        default="mock",
        help="Backend for agent evaluation ('mock' runs deterministic offline stress verification).",
    )
    parser.add_argument("--modes", nargs="+", choices=VALID_MODES, default=["baseline", "full"])
    parser.add_argument("--model", default=None)
    parser.add_argument("--host", default="http://127.0.0.1:11434")
    parser.add_argument("--base-url", default=None)
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--max-steps", type=int, default=8)
    parser.add_argument("--min-interval", type=float, default=1.5)
    args = parser.parse_args(argv)

    if args.compaction_benchmark:
        comp = run_compaction_benchmark()
        stress = run_offline_stress_suite()
        report = generate_html_report(comp, stress)
        print("\n=== REAL PYTEST COMPACTION BENCHMARK (20 TASKS) ===")
        print(json.dumps(comp["summary"], indent=2))
        print("\n=== OFFLINE HARNESS STRESS VERIFICATION ===")
        print(json.dumps(stress["by_mode"], indent=2))
        print(f"\nSaved HTML report to: {report}")
        return 0

    if args.backend == "mock":
        comp = run_compaction_benchmark()
        stress = run_offline_stress_suite()
        report = generate_html_report(comp, stress)
        print(json.dumps({"compaction": comp["summary"], "offline_stress": stress["by_mode"]}, indent=2))
        print(f"Saved report: {report}")
        return 0

    res = run_live_eval(
        backend=args.backend,
        modes=args.modes,
        model=args.model,
        host=args.host,
        base_url=args.base_url,
        limit=args.limit,
        max_steps=args.max_steps,
        min_interval=args.min_interval,
    )
    print("\n=== LIVE EVALUATION SUMMARY ===")
    print(json.dumps(res["by_mode"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
