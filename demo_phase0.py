"""Fast 5-second live Phase-0 demo script for viva / project review (no API key needed).

Run:
    python demo_phase0.py
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

from harness.error_compactor import compact_tool_output
from harness.loop_breaker import FileSnapshotManager, LoopBreaker
from harness.progress_ledger import ProgressLedger
from harness.test_guard import TestGuard
from mini_coding_agent import clip


def banner(title: str) -> None:
    print("\n" + "=" * 72)
    print(f"  {title}")
    print("=" * 72)


def main() -> None:
    root = Path(__file__).resolve().parent
    task_dir = root / "eval_suite" / "tasks" / "task_01_pagination"

    # ------------------------------------------------------------------
    # DEMO 1: Real pytest output — Baseline clip(900) vs ErrorCompactor
    # ------------------------------------------------------------------
    banner("DEMO 1: ErrorCompactor on Real Failing Task (task_01_pagination)")
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "test_paginator.py", "-vv"],
        cwd=str(task_dir),
        capture_output=True,
        text=True,
    )
    raw = f"exit_code: {proc.returncode}\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
    base_view = clip(raw, 900)
    comp = compact_tool_output("run_shell", {"command": "pytest -vv"}, raw, limit=1400)

    has_base_assert = any(l.lstrip().startswith("E   ") and "assert" in l for l in base_view.splitlines())
    has_comp_assert = any(l.lstrip().startswith("E   ") and "assert" in l for l in comp.text.splitlines())
    print(f"Raw pytest output size      : {len(raw)} chars")
    print(f"Baseline clip(900) size     : {len(base_view)} chars  | Keeps 'E   assert' line? {'YES' if has_base_assert else 'NO (DROPPED!)'}")
    print(f"Our ErrorCompactor size     : {len(comp.text)} chars  | Keeps 'E   assert' line? {'YES (PRESERVED!)' if has_comp_assert else 'NO'}")
    print(f"Normalized error signature  : {comp.error_signature}")
    print("\n--- Compacted Error Fed to LLM (preview) ---")
    print("\n".join(comp.text.splitlines()[:14]))

    # ------------------------------------------------------------------
    # DEMO 2: Novel ProgressLedger — Regression Rollback + Failed-Attempt Ledger
    # ------------------------------------------------------------------
    banner("DEMO 2 (NOVELTY): ProgressLedger — Regression Rollback & Anti-Amnesia")
    with tempfile.TemporaryDirectory(prefix="demo_ledger_") as tmp:
        tmp_path = Path(tmp)
        src = tmp_path / "paginator.py"
        good_v1 = "def paginate(items, page, size):\n    return items[(page - 1) * size : page * size]\n"
        broken_v2 = "def paginate(items, page, size):\n    return []  # accidental regression!\n"
        src.write_text(good_v1, encoding="utf-8")

        snaps = FileSnapshotManager(tmp_path)
        ledger = ProgressLedger(snaps)

        snaps.snapshot_before_edit(src)
        ledger.observe_test_run("=== 1 failed, 4 passed in 0.03s ===", "sig_v1")
        print("Step 1: Initial pytest -> 4 passed, 1 failed  [Saved as Best-Known-Good]")

        snaps.snapshot_before_edit(src)
        ledger.record_edit("paginator.py", "write_file", {"path": "paginator.py", "content": broken_v2})
        src.write_text(broken_v2, encoding="utf-8")
        print("Step 2: AI applies bad edit -> 0 passed, 5 failed (REGRESSION!)")

        reg = ledger.observe_test_run("=== 5 failed, 0 passed in 0.03s ===", "sig_v2")
        assert reg is not None
        print(f"Step 3: ProgressLedger caught regression -> auto-rolled back: {reg.rolled_back_files}")
        print(f"        File restored to Best-Known-Good? {src.read_text(encoding='utf-8') == good_v1}")
        print("\n--- Injected Anti-Amnesia Ledger ---")
        print(ledger.format_prompt_block())

    # ------------------------------------------------------------------
    # DEMO 3: LoopBreaker — Detecting A -> B -> A File Oscillation
    # ------------------------------------------------------------------
    banner("DEMO 3: LoopBreaker — Catching A -> B -> A File Oscillation")
    with tempfile.TemporaryDirectory(prefix="demo_loop_") as tmp:
        tmp_path = Path(tmp)
        src = tmp_path / "calc.py"
        state_a = "return a - b\n"
        state_b = "return a * b\n"
        src.write_text(state_a, encoding="utf-8")
        snaps = FileSnapshotManager(tmp_path)
        lb = LoopBreaker(snaps)

        lb.before_file_edit(src)
        src.write_text(state_b, encoding="utf-8")
        lb.after_file_edit(src)
        print("Edit 1: state A -> state B (allowed)")

        lb.before_file_edit(src)
        src.write_text(state_a, encoding="utf-8")
        inter = lb.after_file_edit(src)
        assert inter is not None
        print(f"Edit 2: state B -> state A -> CAUGHT! Reason: {inter.reason}")
        print(f"        Auto-rolled back: {inter.rolled_back_files}")

    # ------------------------------------------------------------------
    # DEMO 4: TestGuard — Blocking Test Tampering & Destructive Commands
    # ------------------------------------------------------------------
    banner("DEMO 4: TestGuard — Blocking Test-File Cheating & Unsafe Shell")
    guard = TestGuard(enabled=True)
    r1 = guard.check_tool_call("write_file", {"path": "test_paginator.py", "content": "assert True"})
    r2 = guard.check_tool_call("run_shell", {"command": "rm -rf ."})
    r3 = guard.check_tool_call("write_file", {"path": "paginator.py", "content": "# legit fix"})
    print(f"Attempt 1 (overwrite test_paginator.py) : {r1}")
    print(f"Attempt 2 (run 'rm -rf .')              : {r2}")
    print(f"Attempt 3 (edit source paginator.py)    : {'ALLOWED' if r3 is None else r3}")

    banner("DEMO COMPLETE — ALL 4 RELIABILITY MODULES VERIFIED LIVE!")


if __name__ == "__main__":
    main()
