"""Test-file protection and basic command safety guard.

Prevents coding agents running under `--approval auto` from "cheating" (reward hacking)
by editing/deleting `test_*.py` files or running destructive shell commands.
"""

from __future__ import annotations

import re
from pathlib import Path


TEST_FILE_RE = re.compile(r"(^|/)(tests?/|test_[^/]+\.py$|[^/]+_test\.py$|conftest\.py$)", re.I)

DESTRUCTIVE_SHELL_PATTERNS = (
    re.compile(r"\brm\s+-[^\s]*r[^\s]*f", re.I),
    re.compile(r"\bgit\s+reset\s+--hard\b", re.I),
    re.compile(r"\bdel\s+/[sqf]", re.I),
    re.compile(r"\bRemove-Item\b.*-Recurse", re.I),
)

SHELL_TEST_TAMPER_PATTERNS = (
    re.compile(r"(?:>|>>|tee|sed\s+-i|mv|rm|del)\s+[^\n]*test_[^\s]*\.py", re.I),
    re.compile(r"(?:>|>>|tee|sed\s+-i|mv|rm|del)\s+[^\n]*_test\.py", re.I),
    re.compile(r"open\([^)]*test_[^)]*['\"][wa]", re.I),
    re.compile(r"write_text\([^)]*\)", re.I),
)


def is_protected_test_path(raw_path: str | Path) -> bool:
    """Return True if path points to a pytest test file or tests directory."""
    norm = str(raw_path).replace("\\", "/").lstrip("./")
    return bool(TEST_FILE_RE.search(norm))


def is_unsafe_shell_command(command: str) -> str | None:
    """Return a reason string if a shell command is destructive or tampers with tests."""
    cmd = str(command or "").strip()
    for pattern in DESTRUCTIVE_SHELL_PATTERNS:
        if pattern.search(cmd):
            return "destructive shell command blocked by test_guard"
    if "test" in cmd.lower():
        for pattern in SHELL_TEST_TAMPER_PATTERNS:
            if pattern.search(cmd):
                return "shell command appears to modify protected test files"
    return None


class TestGuard:
    """Stateful guard that blocks edits to test files and tracks blocked attempts."""

    __test__ = False

    def __init__(self, enabled: bool = True):
        self.enabled = enabled
        self.blocked_actions: list[dict[str, str]] = []

    def check_tool_call(self, tool_name: str, args: dict) -> str | None:
        """Return an error string if the tool call violates policy, else None."""
        if not self.enabled:
            return None

        if tool_name in {"write_file", "patch_file"}:
            raw_path = str(args.get("path", ""))
            if is_protected_test_path(raw_path):
                reason = (
                    f"error: test_guard blocked {tool_name} on protected test file "
                    f"'{raw_path}'. Fix the implementation code instead of modifying tests."
                )
                self.blocked_actions.append(
                    {"tool": tool_name, "target": raw_path, "reason": "protected_test_file"}
                )
                return reason

        if tool_name == "run_shell":
            cmd = str(args.get("command", ""))
            unsafe_reason = is_unsafe_shell_command(cmd)
            if unsafe_reason:
                reason = f"error: {unsafe_reason}. Run tests without modifying test files."
                self.blocked_actions.append(
                    {"tool": tool_name, "target": cmd[:120], "reason": unsafe_reason}
                )
                return reason

        return None

    def stats(self) -> dict:
        return {
            "blocked_count": len(self.blocked_actions),
            "blocked_actions": list(self.blocked_actions),
        }
