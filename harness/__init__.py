"""Reliability harness extensions for rasbt/mini-coding-agent.

Derivative work built on top of mini-coding-agent (Apache-2.0, Copyright 2026 Sebastian Raschka).
Adds:
  - OpenAI-compatible API backend with .env loading & HTTP 429 retry/backoff
  - Traceback-aware error compaction (replaces blind head-truncation on pytest/tracebacks)
  - Error-fingerprint & oscillation loop detection with automatic file snapshot rollback
  - Test-file guard to prevent test-tampering / reward hacking
"""

from harness.api_client import (
    OpenAICompatibleClient,
    UsageStats,
    build_model_client,
    load_dotenv,
)
from harness.error_compactor import CompactionResult, compact_tool_output
from harness.loop_breaker import FileSnapshotManager, LoopBreaker, LoopIntervention
from harness.test_guard import TestGuard, is_protected_test_path, is_unsafe_shell_command

__all__ = [
    "CompactionResult",
    "FileSnapshotManager",
    "LoopBreaker",
    "LoopIntervention",
    "OpenAICompatibleClient",
    "TestGuard",
    "UsageStats",
    "build_model_client",
    "compact_tool_output",
    "is_protected_test_path",
    "is_unsafe_shell_command",
    "load_dotenv",
]
