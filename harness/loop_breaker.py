"""Loop detector with file-snapshot rollback for coding agents.

Catches failure loops that upstream `repeated_tool_call()` misses:
  1. Edit-Test error loops: `patch_file(v1) -> pytest(fail X) -> patch_file(v2) -> pytest(fail X)`
  2. File oscillation loops: file content hashes cycling `A -> B -> A`
  3. Repeated tool errors on the same target (e.g., repeated failing `patch_file`)

On loop detection, automatically rolls back the last edited file(s) to their pre-loop
snapshot and injects a structured strategy-reset message into the tool output.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from harness.error_compactor import normalize_error_signature


@dataclass
class LoopIntervention:
    reason: str
    signature: str
    rolled_back_files: list[str]
    message: str
    should_abort: bool = False


def _sha1(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8", errors="replace")).hexdigest()[:12]


class FileSnapshotManager:
    """In-memory snapshot & rollback manager (works with or without git)."""

    def __init__(self, workspace_root: str | Path):
        self.root = Path(workspace_root).resolve()
        # Maps relative path -> list of prior contents (None means file did not exist yet).
        self._history: dict[str, list[str | None]] = {}
        self._baseline: dict[str, str | None] = {}
        self._last_good: dict[str, str | None] = {}
        self._modified_order: list[str] = []

    def _rel(self, resolved_path: Path) -> str:
        return str(resolved_path.resolve().relative_to(self.root)).replace("\\", "/")

    def snapshot_before_edit(self, resolved_path: Path) -> str:
        """Record file content immediately before a write_file / patch_file tool runs."""
        rel = self._rel(resolved_path)
        content = (
            resolved_path.read_text(encoding="utf-8", errors="replace")
            if resolved_path.is_file()
            else None
        )
        if rel not in self._baseline:
            self._baseline[rel] = content
            self._last_good[rel] = content
        self._history.setdefault(rel, []).append(content)
        if rel in self._modified_order:
            self._modified_order.remove(rel)
        self._modified_order.append(rel)
        return rel

    def mark_checkpoint_good(self) -> None:
        """Update last-known-good snapshots when tests pass."""
        for rel in list(self._baseline.keys()):
            path = self.root / rel
            self._last_good[rel] = (
                path.read_text(encoding="utf-8", errors="replace")
                if path.is_file()
                else None
            )

    def rollback_last_edit(self, rel_path: str | None = None) -> list[str]:
        """Restore the target (or most recently edited) file to its last good/baseline state."""
        targets = [rel_path] if rel_path else list(reversed(self._modified_order))[:1]
        restored: list[str] = []
        for rel in targets:
            if not rel or rel not in self._last_good:
                continue
            target_path = self.root / rel
            snapshot = self._last_good[rel]
            if snapshot is None:
                if target_path.exists():
                    target_path.unlink()
            else:
                target_path.parent.mkdir(parents=True, exist_ok=True)
                target_path.write_text(snapshot, encoding="utf-8")
            restored.append(rel)
        return restored

    def current_hash(self, resolved_path: Path) -> str:
        if not resolved_path.is_file():
            return "MISSING"
        return _sha1(resolved_path.read_text(encoding="utf-8", errors="replace"))


class LoopBreaker:
    """Tracks error fingerprints and file state oscillations to break agent loops."""

    def __init__(
        self,
        snapshots: FileSnapshotManager,
        error_repeat_threshold: int = 2,
        max_interventions: int = 3,
    ):
        self.snapshots = snapshots
        self.error_repeat_threshold = max(2, error_repeat_threshold)
        self.max_interventions = max(1, max_interventions)

        self._error_counts: dict[str, int] = {}
        self._error_samples: dict[str, str] = {}
        self._file_state_hashes: dict[str, list[str]] = {}
        self._last_edited_rel: str | None = None

        # Telemetry
        self.loops_detected: int = 0
        self.rollbacks_performed: int = 0
        self.interventions: list[LoopIntervention] = []

    def before_file_edit(self, resolved_path: Path) -> None:
        rel = self.snapshots.snapshot_before_edit(resolved_path)
        self._last_edited_rel = rel
        current_h = self.snapshots.current_hash(resolved_path)
        states = self._file_state_hashes.setdefault(rel, [])
        if not states:
            states.append(current_h)

    def after_file_edit(self, resolved_path: Path) -> LoopIntervention | None:
        rel = self.snapshots._rel(resolved_path)
        new_h = self.snapshots.current_hash(resolved_path)
        states = self._file_state_hashes.setdefault(rel, [])
        # Oscillation check: file reverted to a previously visited broken state (A -> B -> A).
        if len(states) >= 2 and new_h in states[:-1]:
            states.append(new_h)
            return self._trigger(
                reason="file_oscillation",
                signature=f"osc:{rel}:{new_h}",
                detail=f"File `{rel}` cycled back to a previous state ({new_h}).",
                target_rel=rel,
            )
        states.append(new_h)
        return None

    def observe_tool_result(
        self,
        tool_name: str,
        args: dict[str, Any],
        result_text: str,
        is_error: bool,
        error_signature: str = "",
    ) -> LoopIntervention | None:
        """Inspect a tool outcome and intervene if a failure loop is detected."""
        if not is_error:
            if tool_name == "run_shell":
                self.snapshots.mark_checkpoint_good()
                # Reset error streak after a clean passing run.
                self._error_counts.clear()
            return None

        sig = error_signature or normalize_error_signature(f"{tool_name}:{result_text[:300]}")
        if not sig:
            return None

        self._error_counts[sig] = self._error_counts.get(sig, 0) + 1
        self._error_samples[sig] = result_text[:240].replace("\n", " ")

        if self._error_counts[sig] >= self.error_repeat_threshold:
            count = self._error_counts[sig]
            target_rel = None
            if args.get("path"):
                try:
                    target_rel = str(args["path"]).replace("\\", "/")
                except Exception:
                    target_rel = None
            target_rel = target_rel or self._last_edited_rel
            return self._trigger(
                reason="repeated_error_signature",
                signature=sig,
                detail=(
                    f"Same failure signature ({sig}) occurred {count} times "
                    f"during `{tool_name}`."
                ),
                target_rel=target_rel,
            )
        return None

    def _trigger(
        self,
        reason: str,
        signature: str,
        detail: str,
        target_rel: str | None,
    ) -> LoopIntervention:
        self.loops_detected += 1
        rolled_back = self.snapshots.rollback_last_edit(target_rel)
        if rolled_back:
            self.rollbacks_performed += 1
            # Clear stale oscillation state for rolled-back files.
            for rel in rolled_back:
                self._file_state_hashes.pop(rel, None)

        # Reset this specific error count so the agent gets a clean chance with a new strategy.
        self._error_counts[signature] = 0
        should_abort = self.loops_detected >= self.max_interventions

        rollback_note = (
            f"Rolled back {', '.join(rolled_back)} to the last clean snapshot."
            if rolled_back
            else "No file rollback was needed."
        )
        if should_abort:
            guidance = (
                "Circuit breaker reached maximum loop interventions. "
                "Stop retrying and return a concise <final> report of the root blocker."
            )
        else:
            guidance = (
                "STOP repeating the previous approach. Re-read the failing code and test "
                "expectations carefully, identify a DIFFERENT root cause, and apply a clean fix."
            )

        msg = (
            f"\n[LOOP-BREAKER INTERVENTION #{self.loops_detected} ({reason})]\n"
            f"- Diagnosis: {detail}\n"
            f"- Action taken: {rollback_note}\n"
            f"- Next step: {guidance}"
        )
        intervention = LoopIntervention(
            reason=reason,
            signature=signature,
            rolled_back_files=rolled_back,
            message=msg,
            should_abort=should_abort,
        )
        self.interventions.append(intervention)
        return intervention

    def stats(self) -> dict[str, Any]:
        return {
            "loops_detected": self.loops_detected,
            "rollbacks_performed": self.rollbacks_performed,
            "intervention_reasons": [item.reason for item in self.interventions],
        }
