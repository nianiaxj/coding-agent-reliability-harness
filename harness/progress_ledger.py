"""Progress-aware checkpointing, regression rollback, and failed-attempt memory ledger.

Novel deterministic control layer addressing two failure modes that static
compactors and repeated-error loop breakers miss:
  1. Partial-progress regressions: an edit fixes one bug while breaking
     previously passing tests (e.g., 3 passed -> 1 passed, or SyntaxError).
     ProgressLedger tracks monotonic Best-Known-Good (BKG) pytest scores,
     updates FileSnapshotManager checkpoints whenever pass counts strictly
     improve, and automatically rolls back regressing edits to BKG.
  2. Patch amnesia: small LLMs (4B-8B) forget failed edits once older turns
     fall out of the recent history window and retry the same broken patch.
     ProgressLedger maintains a compact, bounded [FAILED-ATTEMPT LEDGER]
     injected into the prompt so the model avoids repeating failed attempts.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from harness.loop_breaker import FileSnapshotManager

_SUMMARY_LINE_RE = re.compile(
    r"(?:^|\n)=+\s*([^\n=]+?)\s+in\s+[0-9.]+s\s*=+",
    re.MULTILINE,
)
_COUNT_RE = re.compile(r"(\d+)\s+(passed|failed|errors?)\b", re.IGNORECASE)
_COLLECTION_CRASH_RE = re.compile(
    r"(SyntaxError|IndentationError|ImportError|ModuleNotFoundError|Interrupted:\s+\d+\s+error)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class TestScore:
    passed: int
    failed: int
    errors: int

    @property
    def issues(self) -> int:
        return self.failed + self.errors

    def is_better_than(self, other: TestScore | None) -> bool:
        if other is None:
            return True
        # Collection/syntax errors are strictly worse than runnable test suites.
        if self.errors != other.errors:
            return self.errors < other.errors
        if self.passed != other.passed:
            return self.passed > other.passed
        return self.failed < other.failed

    def is_regression_from(self, best: TestScore) -> bool:
        if self.errors > best.errors:
            return True
        if self.errors < best.errors:
            return False
        return self.passed < best.passed or self.failed > best.failed

    def label(self) -> str:
        parts = [f"{self.passed} passed", f"{self.failed} failed"]
        if self.errors:
            parts.append(f"{self.errors} errors")
        return ", ".join(parts)


@dataclass
class LedgerEntry:
    attempt_no: int
    file_path: str
    edit_summary: str
    outcome: str
    score_transition: str
    error_signature: str


@dataclass
class RegressionIntervention:
    rolled_back_files: list[str]
    best_score: TestScore
    new_score: TestScore
    message: str


def parse_pytest_score(text: str) -> TestScore | None:
    """Extract (passed, failed, errors) counts from raw pytest output."""
    if not text:
        return None

    # Prefer the final pytest summary banner line (`=== 2 failed, 3 passed in 0.04s ===`).
    matches = _SUMMARY_LINE_RE.findall(text)
    target = matches[-1] if matches else ""

    if not target:
        # Fallback: inspect last 6 non-empty lines for summary counts.
        tail = "\n".join(line for line in text.splitlines()[-6:] if line.strip())
        if _COUNT_RE.search(tail):
            target = tail

    if target:
        passed = 0
        failed = 0
        errors = 0
        found_any = False
        for count_str, kind in _COUNT_RE.findall(target):
            val = int(count_str)
            k = kind.lower()
            if k == "passed":
                passed = val
                found_any = True
            elif k == "failed":
                failed = val
                found_any = True
            elif k.startswith("error"):
                errors = val
                found_any = True
        if found_any:
            return TestScore(passed=passed, failed=failed, errors=errors)

    # Collection / syntax crash during pytest prevents normal test execution.
    if "pytest" in text.lower() or "exit_code:" in text.lower():
        if _COLLECTION_CRASH_RE.search(text):
            return TestScore(passed=0, failed=0, errors=1)

    return None


def summarize_edit(tool_name: str, args: dict[str, Any]) -> str:
    """Create a short one-line summary of a write_file / patch_file edit."""
    if tool_name == "patch_file":
        old = str(args.get("old", "")).strip().splitlines()
        new = str(args.get("new", "")).strip().splitlines()
        old_s = (old[0][:36] if old else "").strip()
        new_s = (new[0][:36] if new else "").strip()
        return f"patch `{old_s}` -> `{new_s}`"
    if tool_name == "write_file":
        content = str(args.get("content", "")).strip().splitlines()
        first = (content[0][:42] if content else "").strip()
        return f"write_file ({len(content)} lines, starts `{first}`)"
    return tool_name


class ProgressLedger:
    """Monotonic Best-Known-Good checkpointer + failed-attempt anti-amnesia ledger."""

    def __init__(self, snapshots: FileSnapshotManager, max_entries: int = 5):
        self.snapshots = snapshots
        self.max_entries = max(1, max_entries)

        self.best_score: TestScore | None = None
        self.entries: list[LedgerEntry] = []
        self._attempt_counter: int = 0
        self._pending_edit_file: str | None = None
        self._pending_edit_summary: str | None = None

        # Telemetry
        self.checkpoints_saved: int = 0
        self.regressions_caught: int = 0
        self.regression_rollbacks: int = 0

    def record_edit(self, rel_path: str, tool_name: str, args: dict[str, Any]) -> None:
        self._pending_edit_file = rel_path
        self._pending_edit_summary = summarize_edit(tool_name, args)

    def observe_test_run(
        self,
        raw_output: str,
        error_signature: str = "",
    ) -> RegressionIntervention | None:
        """Analyze pytest output, advance BKG checkpoint on progress, or roll back regressions."""
        score = parse_pytest_score(raw_output)
        if score is None:
            return None

        # Case 1: First observed baseline score OR strictly improved progress.
        if score.is_better_than(self.best_score):
            self.best_score = score
            self.snapshots.mark_checkpoint_good()
            self.checkpoints_saved += 1
            self._pending_edit_file = None
            self._pending_edit_summary = None
            return None

        # Case 2: Regression compared to Best-Known-Good checkpoint!
        assert self.best_score is not None
        if score.is_regression_from(self.best_score):
            self.regressions_caught += 1
            restored = self.snapshots.rollback_last_edit(self._pending_edit_file)
            self.regression_rollbacks += len(restored)
            self._attempt_counter += 1
            self._append_entry(
                LedgerEntry(
                    attempt_no=self._attempt_counter,
                    file_path=self._pending_edit_file or "(unknown)",
                    edit_summary=self._pending_edit_summary or "edit",
                    outcome="REGRESSION_ROLLED_BACK",
                    score_transition=f"{self.best_score.label()} -> {score.label()}",
                    error_signature=error_signature or "regression",
                )
            )
            self._pending_edit_file = None
            self._pending_edit_summary = None

            restored_str = ", ".join(restored) if restored else "none"
            msg = (
                f"\n[REGRESSION ROLLBACK #{self.regressions_caught}]\n"
                f"reason: test score regressed from Best-Known-Good ({self.best_score.label()}) "
                f"to ({score.label()})\n"
                f"rolled_back_files: {restored_str}\n"
                f"action: Your edit broke previously passing tests and was reverted to the "
                f"Best-Known-Good checkpoint. Consult the Failed-Attempt Ledger and try a "
                f"targeted fix that preserves passing tests."
            )
            return RegressionIntervention(
                rolled_back_files=restored,
                best_score=self.best_score,
                new_score=score,
                message=msg,
            )

        # Case 3: No regression, but also no progress after an edit -> record in ledger.
        if self._pending_edit_file is not None and score.issues > 0:
            self._attempt_counter += 1
            self._append_entry(
                LedgerEntry(
                    attempt_no=self._attempt_counter,
                    file_path=self._pending_edit_file,
                    edit_summary=self._pending_edit_summary or "edit",
                    outcome="NO_PROGRESS",
                    score_transition=f"{self.best_score.label()} -> {score.label()}",
                    error_signature=error_signature or "unchanged",
                )
            )
            self._pending_edit_file = None
            self._pending_edit_summary = None

        return None

    def _append_entry(self, entry: LedgerEntry) -> None:
        self.entries.append(entry)
        if len(self.entries) > self.max_entries:
            self.entries = self.entries[-self.max_entries :]

    def format_prompt_block(self) -> str:
        """Compact failed-attempt ledger injected into agent context to prevent patch amnesia."""
        if not self.entries and self.best_score is None:
            return ""
        lines: list[str] = ["[PROGRESS & FAILED-ATTEMPT LEDGER]"]
        if self.best_score is not None:
            lines.append(f"- Best-Known-Good test score: {self.best_score.label()}")
        if self.entries:
            lines.append("- Failed/regressed attempts (DO NOT REPEAT):")
            for e in self.entries:
                lines.append(
                    f"  #{e.attempt_no} [{e.outcome}] {e.file_path}: {e.edit_summary} "
                    f"({e.score_transition}; sig={e.error_signature})"
                )
        return "\n".join(lines)

    def stats(self) -> dict[str, Any]:
        return {
            "bkg_checkpoints_saved": self.checkpoints_saved,
            "regressions_caught": self.regressions_caught,
            "regression_rollbacks": self.regression_rollbacks,
            "failed_attempts_logged": len(self.entries),
            "best_passed": self.best_score.passed if self.best_score else 0,
        }
