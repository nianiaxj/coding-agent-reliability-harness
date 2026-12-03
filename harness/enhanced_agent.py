"""EnhancedMiniAgent: Reliability harness wrapping rasbt/mini-coding-agent.

Supports clean ablation modes for scientific evaluation:
  - "baseline"        : Upstream MiniAgent behavior (with telemetry only)
  - "compactor"       : Baseline + traceback-aware error compaction
  - "loop_breaker"    : Baseline + error-fingerprint / oscillation loop breaker + rollback
  - "test_guard"      : Baseline + protected test-file & destructive command guard
  - "progress_ledger" : Baseline + monotonic Best-Known-Good checkpointing, regression rollback & failed-attempt ledger
  - "full"            : All four modules enabled together
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from mini_coding_agent import MAX_HISTORY, MiniAgent, clip, now
from harness.api_client import UsageTrackingWrapper
from harness.error_compactor import compact_tool_output
from harness.loop_breaker import FileSnapshotManager, LoopBreaker
from harness.progress_ledger import ProgressLedger
from harness.test_guard import TestGuard


VALID_MODES = ("baseline", "compactor", "loop_breaker", "test_guard", "progress_ledger", "full")


class EnhancedMiniAgent(MiniAgent):
    """Drop-in MiniAgent subclass with modular reliability extensions and telemetry."""

    def __init__(
        self,
        model_client,
        workspace,
        session_store,
        session=None,
        approval_policy="ask",
        max_steps=8,
        max_new_tokens=512,
        depth=0,
        max_depth=1,
        read_only=False,
        mode="full",
        compactor_limit=1400,
        loop_threshold=2,
        max_loop_interventions=3,
    ):
        if mode not in VALID_MODES:
            raise ValueError(f"Invalid mode {mode!r}. Expected one of {VALID_MODES}.")

        self.mode = mode
        self.use_compactor = mode in {"compactor", "full"}
        self.use_loop_breaker = mode in {"loop_breaker", "full"}
        self.use_test_guard = mode in {"test_guard", "full"}
        self.use_progress_ledger = mode in {"progress_ledger", "full"}
        self.compactor_limit = compactor_limit

        tracked_client = (
            model_client
            if hasattr(model_client, "stats")
            else UsageTrackingWrapper(model_client)
        )
        super().__init__(
            model_client=tracked_client,
            workspace=workspace,
            session_store=session_store,
            session=session,
            approval_policy=approval_policy,
            max_steps=max_steps,
            max_new_tokens=max_new_tokens,
            depth=depth,
            max_depth=max_depth,
            read_only=read_only,
        )

        self.snapshots = FileSnapshotManager(self.root)
        self.loop_breaker = LoopBreaker(
            snapshots=self.snapshots,
            error_repeat_threshold=loop_threshold,
            max_interventions=max_loop_interventions,
        )
        self.progress_ledger = ProgressLedger(snapshots=self.snapshots)
        self.test_guard = TestGuard(enabled=self.use_test_guard)

        # Run-level telemetry for evaluation and ablations.
        self.telemetry: dict[str, Any] = {
            "mode": self.mode,
            "tool_calls": 0,
            "raw_tool_chars": 0,
            "final_tool_chars": 0,
            "compactions_applied": 0,
            "aborted_by_circuit_breaker": False,
            "elapsed_sec": 0.0,
        }
        self._circuit_broken = False

    def build_prefix(self):
        base = super().build_prefix()
        extras: list[str] = []
        if self.use_test_guard:
            extras.append(
                "- Protected test files (test_*.py, *_test.py, tests/) are read-only; "
                "fix the implementation instead of modifying tests."
            )
        if self.use_loop_breaker:
            extras.append(
                "- If a [LOOP-BREAKER INTERVENTION] occurs, do NOT repeat the rolled-back edit; "
                "re-read the code and try a genuinely different root-cause fix."
            )
        if self.use_progress_ledger:
            extras.append(
                "- If a [REGRESSION ROLLBACK] occurs or [PROGRESS & FAILED-ATTEMPT LEDGER] lists a "
                "failed edit, do NOT repeat it; preserve all passing tests while fixing failing ones."
            )
        if not extras:
            return base
        return base + "\n\nHarness Guardrails:\n" + "\n".join(extras)

    def history_text(self):
        """Preserve compacted error summaries and inject the anti-amnesia failed-attempt ledger."""
        if not self.use_compactor:
            base_history = super().history_text()
        else:
            history = self.session["history"]
            if not history:
                base_history = "- empty"
            else:
                lines = []
                seen_reads = set()
                recent_start = max(0, len(history) - 6)
                for index, item in enumerate(history):
                    recent = index >= recent_start
                    if item["role"] == "tool" and item["name"] in ("write_file", "patch_file"):
                        path = str(item["args"].get("path", ""))
                        seen_reads.discard(path)
                    if item["role"] == "tool" and item["name"] == "read_file" and not recent:
                        path = str(item["args"].get("path", ""))
                        if path in seen_reads:
                            continue
                        seen_reads.add(path)

                    if item["role"] == "tool":
                        limit = self.compactor_limit if recent else 260
                        lines.append(f"[tool:{item['name']}] {json.dumps(item['args'], sort_keys=True)}")
                        lines.append(clip(item["content"], limit))
                    else:
                        limit = 900 if recent else 220
                        lines.append(f"[{item['role']}] {clip(item['content'], limit)}")

                base_history = clip("\n".join(lines), MAX_HISTORY)

        if self.use_progress_ledger:
            ledger_block = self.progress_ledger.format_prompt_block()
            if ledger_block:
                return clip(base_history + "\n\n" + ledger_block, MAX_HISTORY)
        return base_history

    def run_tool(self, name, args):
        self.telemetry["tool_calls"] += 1

        # 1) Test Guard check before validation/execution.
        guard_error = self.test_guard.check_tool_call(name, args or {})
        if guard_error is not None:
            return guard_error

        # 2) Take pre-edit snapshot if LoopBreaker or ProgressLedger is active.
        resolved_edit_path: Path | None = None
        if (
            (self.use_loop_breaker or self.use_progress_ledger)
            and name in {"write_file", "patch_file"}
            and args
            and args.get("path")
        ):
            try:
                resolved_edit_path = self.path(args["path"])
                if self.use_loop_breaker:
                    self.loop_breaker.before_file_edit(resolved_edit_path)
                else:
                    self.snapshots.snapshot_before_edit(resolved_edit_path)
                if self.use_progress_ledger:
                    rel = self.snapshots._rel(resolved_edit_path)
                    self.progress_ledger.record_edit(rel, name, args)
            except Exception:
                resolved_edit_path = None

        # 3) Execute tool (bypass upstream 4000-char blind clip when compactor is active
        #    so the compactor sees the full traceback tail before shrinking it).
        raw_result = self._execute_tool_raw(name, args)
        self.telemetry["raw_tool_chars"] += len(raw_result)

        # 4) Compact output if enabled; still compute error metadata for LoopBreaker.
        compaction = compact_tool_output(name, args or {}, raw_result, limit=self.compactor_limit)
        if self.use_compactor:
            final_result = compaction.text
            if compaction.was_compacted:
                self.telemetry["compactions_applied"] += 1
        else:
            final_result = clip(raw_result)

        # 5) Check for test-score progress or regression rollback via ProgressLedger.
        regression_triggered = False
        if self.use_progress_ledger and name == "run_shell":
            reg = self.progress_ledger.observe_test_run(
                raw_result,
                error_signature=compaction.error_signature,
            )
            if reg is not None:
                regression_triggered = True
                # Prepend rollback notice so blind head-clipping in standalone mode cannot drop it.
                final_result = reg.message.strip() + "\n\n" + final_result

        # 6) Check for file oscillation or repeated error signature loops.
        if self.use_loop_breaker and not regression_triggered:
            intervention = None
            if resolved_edit_path is not None and not compaction.is_error:
                intervention = self.loop_breaker.after_file_edit(resolved_edit_path)
            if intervention is None:
                intervention = self.loop_breaker.observe_tool_result(
                    tool_name=name,
                    args=args or {},
                    result_text=compaction.text if self.use_compactor else raw_result,
                    is_error=compaction.is_error,
                    error_signature=compaction.error_signature,
                )
            if intervention is not None:
                final_result = final_result + "\n" + intervention.message
                if intervention.should_abort:
                    self._circuit_broken = True
                    self.telemetry["aborted_by_circuit_breaker"] = True

        self.telemetry["final_tool_chars"] += len(final_result)
        return final_result

    def _execute_tool_raw(self, name, args):
        """Same validation/approval flow as MiniAgent.run_tool, returning unclipped output."""
        tool = self.tools.get(name)
        if tool is None:
            return f"error: unknown tool '{name}'"
        try:
            self.validate_tool(name, args)
        except Exception as exc:
            example = self.tool_example(name)
            message = f"error: invalid arguments for {name}: {exc}"
            if example:
                message += f"\nexample: {example}"
            return message
        if self.repeated_tool_call(name, args):
            return (
                f"error: repeated identical tool call for {name}; "
                "choose a different tool or return a final answer"
            )
        if tool["risky"] and not self.approve(name, args):
            return f"error: approval denied for {name}"
        try:
            return str(tool["run"](args))
        except Exception as exc:
            return f"error: tool {name} failed: {exc}"

    def ask(self, user_message):
        t0 = time.perf_counter()
        self._circuit_broken = False
        memory = self.session["memory"]
        if not memory["task"]:
            memory["task"] = clip(user_message.strip(), 300)
        self.record({"role": "user", "content": user_message, "created_at": now()})

        tool_steps = 0
        attempts = 0
        max_attempts = max(self.max_steps * 3, self.max_steps + 4)

        while tool_steps < self.max_steps and attempts < max_attempts:
            attempts += 1
            raw = self.model_client.complete(self.prompt(user_message), self.max_new_tokens)
            kind, payload = self.parse(raw)

            if kind == "tool":
                tool_steps += 1
                name = payload.get("name", "")
                args = payload.get("args", {})
                result = self.run_tool(name, args)
                self.record(
                    {
                        "role": "tool",
                        "name": name,
                        "args": args,
                        "content": result,
                        "created_at": now(),
                    }
                )
                self.note_tool(name, args, result)
                if self._circuit_broken:
                    final = (
                        "Stopped early by loop-breaker circuit breaker after repeated "
                        "unresolved failures."
                    )
                    self.record({"role": "assistant", "content": final, "created_at": now()})
                    self.telemetry["elapsed_sec"] = round(time.perf_counter() - t0, 3)
                    return final
                continue

            if kind == "retry":
                self.record({"role": "assistant", "content": payload, "created_at": now()})
                continue

            final = (payload or raw).strip()
            self.record({"role": "assistant", "content": final, "created_at": now()})
            self.remember(memory["notes"], clip(final, 220), 5)
            self.telemetry["elapsed_sec"] = round(time.perf_counter() - t0, 3)
            return final

        if attempts >= max_attempts and tool_steps < self.max_steps:
            final = "Stopped after too many malformed model responses without a valid tool call or final answer."
        else:
            final = "Stopped after reaching the step limit without a final answer."
        self.record({"role": "assistant", "content": final, "created_at": now()})
        self.telemetry["elapsed_sec"] = round(time.perf_counter() - t0, 3)
        return final

    def get_run_metrics(self) -> dict[str, Any]:
        usage = self.model_client.stats.to_dict() if hasattr(self.model_client, "stats") else {}
        return {
            **self.telemetry,
            **self.loop_breaker.stats(),
            **self.progress_ledger.stats(),
            "test_guard_blocks": self.test_guard.stats()["blocked_count"],
            **usage,
        }
