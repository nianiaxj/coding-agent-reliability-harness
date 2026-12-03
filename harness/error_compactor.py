"""Traceback-aware & pytest-aware error compactor.

Baseline mini_coding_agent.py uses blind head-truncation (`clip(text, 900)` in history_text),
which routinely chops off the actual `FAILED` summary and `AssertionError` diff at the bottom
of verbose pytest / Python traceback logs.

This module extracts high-signal error diagnostics while shrinking context length:
  1. Preserves exit_code and test summary counts (e.g. `2 failed, 3 passed`).
  2. Extracts `FAILED ...` lines and `E   ...` assertion diffs from pytest output.
  3. Extracts user-code traceback frames (dropping noisy site-packages/pytest internals).
  4. Emits a stable normalized error signature for downstream loop detection.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Any


NOISY_FRAME_MARKERS = (
    "site-packages",
    "dist-packages",
    "_pytest",
    "pluggy",
    "importlib._bootstrap",
    "lib\\python",
    "lib/python",
    "pythonsoftwarefoundation",
)

EXCEPTION_LINE_RE = re.compile(
    r"^(?:E\s+)?([A-Za-z_][A-Za-z0-9_.]*(?:Error|Exception|Warning|Exit|Failure)\b.*)$"
)
FAILED_SUMMARY_RE = re.compile(r"^(FAILED|ERROR)\s+(\S+.*)$")
PYTEST_STATUS_LINE_RE = re.compile(r"^([A-Za-z0-9_./\\-]+\.py::\S+)\s+(FAILED|ERROR)\b")
SHORT_STATS_RE = re.compile(r"^=+\s+.*\b(failed|passed|error|errors)\b.*=+$", re.I)
FILE_FRAME_RE = re.compile(r'^\s*File\s+"([^"]+)",\s+line\s+(\d+),\s+in\s+(.+)$')
PYTEST_LOC_RE = re.compile(r"^([A-Za-z0-9_./\\-]+\.py):(\d+):\s*(.+)$")


@dataclass
class CompactionResult:
    text: str
    raw_chars: int
    compacted_chars: int
    was_compacted: bool
    is_error: bool
    error_signature: str

    @property
    def saved_chars(self) -> int:
        return max(0, self.raw_chars - self.compacted_chars)

    @property
    def compression_ratio(self) -> float:
        if self.raw_chars <= 0:
            return 1.0
        return round(self.compacted_chars / self.raw_chars, 3)


def normalize_error_signature(text: str) -> str:
    """Create a stable fingerprint for an error, ignoring volatile addresses/temp paths."""
    cleaned = text.strip()
    if not cleaned:
        return ""
    # Strip memory addresses, temp directory prefixes, and duration floats.
    cleaned = re.sub(r"0x[0-9a-fA-F]+", "0xADDR", cleaned)
    cleaned = re.sub(r"\bin\s+\d+\.\d+s\b", "in <T>s", cleaned)
    cleaned = re.sub(r"[A-Za-z]:\\[^\s'\"]+\\([^\\\s'\"]+)", r"\1", cleaned)
    cleaned = re.sub(r"/(?:tmp|var|private)/[^\s'\"]+/([^/\s'\"]+)", r"\1", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip().lower()
    return hashlib.sha1(cleaned.encode("utf-8")).hexdigest()[:12]


def _is_noisy_frame(file_path: str) -> bool:
    low = file_path.lower()
    return any(marker in low for marker in NOISY_FRAME_MARKERS)


def _extract_exit_code(text: str) -> int | None:
    match = re.search(r"^exit_code:\s*(-?\d+)", text, re.M)
    if not match:
        return None
    return int(match.group(1))


def _compact_pytest_or_traceback(raw: str, limit: int) -> tuple[str, str]:
    """Return (compacted_text, key_error_text_for_signature)."""
    lines = raw.splitlines()
    exit_code = _extract_exit_code(raw)

    failed_tests: list[str] = []
    assertion_lines: list[str] = []
    user_frames: list[str] = []
    exception_lines: list[str] = []
    summary_footers: list[str] = []

    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if FAILED_SUMMARY_RE.match(stripped):
            failed_tests.append(stripped)
        elif PYTEST_STATUS_LINE_RE.match(stripped):
            m_st = PYTEST_STATUS_LINE_RE.match(stripped)
            failed_tests.append(f"{m_st.group(2)} {m_st.group(1)}")
        elif SHORT_STATS_RE.match(stripped):
            summary_footers.append(stripped)
        elif stripped.startswith("E   ") or stripped.startswith("E\t"):
            assertion_lines.append(stripped)
        elif stripped.startswith("> "):
            # Pytest failing source line indicator
            user_frames.append(stripped)
        else:
            m_frame = FILE_FRAME_RE.match(line)
            if m_frame:
                fpath, lineno, func = m_frame.groups()
                if not _is_noisy_frame(fpath):
                    code_line = lines[i + 1].strip() if i + 1 < len(lines) else ""
                    entry = f'File "{fpath}", line {lineno}, in {func}'
                    if code_line:
                        entry += f" -> {code_line}"
                    user_frames.append(entry)
                    i += 2
                    continue
            m_loc = PYTEST_LOC_RE.match(stripped)
            if m_loc and not _is_noisy_frame(m_loc.group(1)):
                user_frames.append(stripped)
            elif EXCEPTION_LINE_RE.match(stripped):
                exception_lines.append(stripped)
        i += 1

    def dedupe(seq: list[str], cap: int) -> list[str]:
        out: list[str] = []
        seen: set[str] = set()
        for item in seq:
            if item not in seen:
                seen.add(item)
                out.append(item)
            if len(out) >= cap:
                break
        return out

    failed_tests = dedupe(failed_tests, 8)
    assertion_lines = dedupe(assertion_lines, 12)
    user_frames = dedupe(user_frames, 8)
    exception_lines = dedupe(exception_lines, 6)
    summary_footers = dedupe(summary_footers, 2)

    sections: list[str] = []
    if exit_code is not None:
        sections.append(f"exit_code: {exit_code}")
    sections.append("[compacted error summary]")
    if summary_footers:
        sections.append("Summary: " + " | ".join(summary_footers))
    if failed_tests:
        sections.append("Failed tests:\n" + "\n".join(f"- {item}" for item in failed_tests))
    if assertion_lines:
        sections.append("Assertions / Details:\n" + "\n".join(assertion_lines))
    if exception_lines:
        sections.append("Exceptions:\n" + "\n".join(exception_lines))
    if user_frames:
        sections.append("Relevant code frames:\n" + "\n".join(user_frames))

    # If structured extraction found nothing useful, preserve head + tail (tail holds errors!).
    if len(sections) <= 2:
        half = max(120, (limit - 60) // 2)
        if len(raw) <= limit:
            compacted = raw
        else:
            compacted = (
                raw[:half].rstrip()
                + f"\n...[compacted {len(raw) - 2 * half} middle chars]...\n"
                + raw[-half:].lstrip()
            )
        sig_basis = "\n".join(lines[-6:])
        return compacted, sig_basis

    compacted = "\n".join(sections)
    if len(compacted) > limit:
        compacted = compacted[: limit - 24].rstrip() + "\n...[compacted tail]"

    sig_parts = failed_tests + assertion_lines[:4] + exception_lines[:3]
    sig_basis = "\n".join(sig_parts) if sig_parts else compacted
    return compacted, sig_basis


def compact_tool_output(
    tool_name: str,
    args: dict[str, Any],
    raw_output: str,
    limit: int = 1600,
) -> CompactionResult:
    """Compact tool output intelligently while computing an error fingerprint."""
    raw = str(raw_output)
    raw_len = len(raw)
    exit_code = _extract_exit_code(raw) if tool_name == "run_shell" else None

    is_tool_error = raw.lstrip().startswith("error:")
    is_shell_error = (exit_code is not None and exit_code != 0) or (
        "Traceback (most recent call last):" in raw
    )
    is_error = is_tool_error or is_shell_error

    if is_tool_error:
        sig = normalize_error_signature(f"{tool_name}:{raw.splitlines()[0]}")
        text = raw if raw_len <= limit else raw[:limit] + f"\n...[truncated {raw_len - limit} chars]"
        return CompactionResult(
            text=text,
            raw_chars=raw_len,
            compacted_chars=len(text),
            was_compacted=len(text) < raw_len,
            is_error=True,
            error_signature=sig,
        )

    if tool_name == "run_shell":
        has_pytest_or_tb = (
            "Traceback (most recent call last):" in raw
            or "short test summary info" in raw
            or "FAILED " in raw
            or "AssertionError" in raw
            or "E   " in raw
        )
        if is_shell_error and (has_pytest_or_tb or raw_len > limit):
            compacted, sig_basis = _compact_pytest_or_traceback(raw, limit=limit)
            sig = normalize_error_signature(sig_basis)
            return CompactionResult(
                text=compacted,
                raw_chars=raw_len,
                compacted_chars=len(compacted),
                was_compacted=len(compacted) < raw_len,
                is_error=True,
                error_signature=sig,
            )
        if is_shell_error:
            sig = normalize_error_signature(raw[-400:])
            return CompactionResult(
                text=raw,
                raw_chars=raw_len,
                compacted_chars=raw_len,
                was_compacted=False,
                is_error=True,
                error_signature=sig,
            )
        # Successful shell output: keep concise tail if verbose (e.g., long pytest pass output).
        if raw_len > limit:
            head = max(160, limit // 3)
            tail = max(200, limit - head - 50)
            compacted = (
                raw[:head].rstrip()
                + f"\n...[compacted {raw_len - head - tail} middle chars]...\n"
                + raw[-tail:].lstrip()
            )
            return CompactionResult(
                text=compacted,
                raw_chars=raw_len,
                compacted_chars=len(compacted),
                was_compacted=True,
                is_error=False,
                error_signature="",
            )

    # Non-error / non-shell tool outputs: standard clipping only if over limit.
    if raw_len > limit:
        text = raw[:limit] + f"\n...[truncated {raw_len - limit} chars]"
        return CompactionResult(
            text=text,
            raw_chars=raw_len,
            compacted_chars=len(text),
            was_compacted=True,
            is_error=False,
            error_signature="",
        )
    return CompactionResult(
        text=raw,
        raw_chars=raw_len,
        compacted_chars=raw_len,
        was_compacted=False,
        is_error=False,
        error_signature="",
    )
