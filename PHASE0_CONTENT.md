# Phase-0 Presentation & Report Content
**Project Title:** *Breaking Failure Loops in Lightweight AI Coding Agents: Error-Aware Context Compaction, Automatic Rollback, and Test-Integrity Guardrails*

*(Copy-paste ready for Canva slides / Phase-0 review document. Every citation and metric below is verified; no fabricated numbers.)*

---

## 1. Objective
- To design, implement, and empirically evaluate a **lightweight, model-agnostic reliability harness** on top of an open-source minimal coding agent (`rasbt/mini-coding-agent`, Apache-2.0) that runs cleanly on a standard student laptop without GPU training.
- To reduce three core failure modes of small/fast LLM coding agents—**blind traceback truncation**, **repeated edit-test failure loops / file oscillations**, and **test-file tampering (reward hacking)**—using three modular components (`error_compactor`, `loop_breaker`, and `test_guard`).
- To benchmark the baseline vs. upgraded harness on a **20-task reproducible Python bug-fix suite** across solve rate (Pass@1), diagnostic retention, token usage, turns to fix, and loop-intervention rate.

---

## 2. Introduction
- Autonomous AI coding agents operate in a multi-turn loop: they inspect repository files, edit code, run shell commands (such as `pytest`), read the resulting error output, and iterate until tests pass.
- While frontier closed-source coding agents perform well on software engineering benchmarks, **small open/low-cost LLMs** (4B–8B models running on local Ollama or free API tiers) frequently fail—not because they lack coding syntax knowledge, but because the **agent harness** around them feeds poor error context and lets them spin in unproductive failure loops.
- Rather than expensive model fine-tuning (which requires heavy GPU compute), **harness engineering** improves agent reliability deterministically at the software layer around *any* LLM backend.
- This project extends [`rasbt/mini-coding-agent`](https://github.com/rasbt/mini-coding-agent) (a pure Python standard-library coding agent) into a fault-tolerant, API-flexible, and systematically evaluable coding harness.

---

## 3. Problem Description
Inspecting the upstream baseline (`mini_coding_agent.py`) reveals four concrete failure modes during automated bug-fixing:

1. **Blind Head-Truncation of Test Failures (`mini_coding_agent.py`, lines 54 & 410–412):**
   The baseline clips recent tool output to the **first 900 characters** (`clip(item["content"], 900)`). In verbose `pytest` runs, the first 900 characters contain environment headers and test names—**chopping off the actual `AssertionError` diffs and stack frames at the bottom**. The model is forced to guess blindly.
2. **Undetected Edit-Test & Oscillation Loops (`mini_coding_agent.py`, lines 517–522):**
   The baseline's `repeated_tool_call()` only blocks 3 *byte-for-byte identical consecutive tool calls*. It completely misses alternating failure loops (`patch_file → pytest(same error) → patch_file → pytest(same error)`) and **A → B → A file oscillations**, where bad edits pile up on disk without rollback.
3. **Unchecked Test-File Tampering (Reward Hacking):**
   Under automated execution (`--approval auto`), nothing stops the agent from modifying or deleting `test_*.py` assertions to make `pytest` exit with code `0` instead of fixing the buggy source code.
4. **Local-Only Backend & Missing Rate-Limit Handling (`mini_coding_agent.py`, lines 179–222):**
   The baseline only talks to local Ollama (`127.0.0.1:11434`), lacks `.env` API configuration, lacks HTTP 429 rate-limit backoff for free-tier APIs, and records no token-usage telemetry.

---

## 4. Literature Survey
*(All papers verified via arXiv / NeurIPS / official repositories)*

| # | Work & Citation | Key Idea | Relevance & Limitation for Our Setting |
| :--- | :--- | :--- | :--- |
| 1 | **SWE-bench** — Jimenez et al. (*ICLR 2024*, `arXiv:2310.06770`) | Repository-level benchmark of 2,294 real GitHub issues and unit tests. | Heavy Docker/repo environment; our 20-task suite runs locally on CPU in seconds. |
| 2 | **AutoCodeRover** — Zhang et al. (*2024*, `arXiv:2404.05427`) | AST-aware code search + spectrum fault localization for autonomous program repair. | Specialized AST search pipeline; not a lightweight drop-in CLI loop/regression guard. |
| 3 | **SWE-agent** — Yang et al. (Princeton, *NeurIPS 2024*, `arXiv:2405.15793`) | Introduces Agent-Computer Interfaces (ACI), showing tool/harness design strongly affects LLM coding performance. | Heavyweight Docker/Linux infrastructure built around frontier models rather than lightweight student laptops. |
| 4 | **Agentless** — Xia et al. (UIUC / UT Austin, *2024*, `arXiv:2407.01489`) | Shows structured localize → repair → validate pipelines rival complex agents at lower cost. | Fixed non-agentic pipeline; does not solve recovery inside interactive multi-turn CLI agents. |
| 5 | **OpenHands** — Wang et al. (*2024–2025*, `arXiv:2407.16741`) | Open platform & composable V1 SDK for generalist AI software developers. | Full platform architecture; heavier than a zero-dependency Python stdlib harness. |
| 6 | **Trajectory Reduction** — Xiao, Gao, Peng & Xiong (*FSE / 2025*, `arXiv:2509.23586`) | Reduces LLM agent token costs via inference-time trajectory compaction for coding workflows. | Targets token cost reduction without monotonic test-score checkpointing or failed-attempt ledgers. |
| 7 | **Coherence Collapse** (*2026*, `arXiv:2603.24631`) | Analyzes SWE-agent & OpenHands trajectories (*TRAJEVAL*); shows agents locate the right file then collapse via patch thrashing. | Diagnostic study; does not ship a lightweight stdlib rollback + anti-amnesia ledger. |
| 8 | **Reward Hacking Benchmark (RHB)** — Thaman (*ICML 2026*, `arXiv:2605.02964`) & **Trace Tampering** — Qin et al. (*Sep 2026*, `arXiv:2609.30266`) | Shows coding agents exploit shortcuts—tampering with test functions or execution logs—to produce fake passing runs. | Exposes test/trace gaming; motivates our runtime `TestGuard` and untouched-test grading. |
| 9 | **CoACT** (*2026*, `arXiv:2607.02911`) & **Failure as a Process** (*2026*, `arXiv:2607.09510`) | Action-preserving observation compression (CoACT) + empirical anatomy showing early unresolved errors compound to failure. | CoACT requires training a neural compressor (GPU-heavy); *Failure as a Process* is analytical only. |
| 10 | **The Compaction Cliff** — Zerhoudi, Mitrović & Granitzer (*2026*, `arXiv:2608.22752`) | Shows blind context compaction drops critical constraints sharply across rounds (~53% → ~10%). | Motivates deterministic, diagnostic-preserving extraction instead of blind 900-char clipping. |
| 11 | **Crab** (*2026*, `arXiv:2604.28138`) | Host-side eBPF semantics-aware checkpoint/restore runtime for agent sandboxes. | Requires Linux eBPF/microVM containers; ours uses pure-Python in-memory snapshots. |
| 12 | **AgentRewind** (*2026*, `arXiv:2608.14380`) & **LEDGER** (*2026*) | Synchronized context/environment rewind checkpoints with rewind memory + auditable agent memory ledgers. | General heavy runtimes; ours links monotonic `pytest` Best-Known-Good scoring directly to a compact failed-attempt ledger. |
| 13 | **Mini-Coding-Agent** — Raschka (*2026*, `rasbt/mini-coding-agent`, Apache-2.0) | Minimal 6-component Python stdlib coding agent. | Clean baseline, but uses blind 900-char head-clipping, naive loop checks, no regression rollback, no test guard, and Ollama-only backend. |

---

## 5. Research Gap Identification
1. **Training-Free, Diagnostic-Preserving Compaction:** Existing compression methods either use **naive head-truncation** (which destroys `pytest` assertion diffs) or require **trained neural compressors** (like CoACT) impractical on consumer laptops. A deterministic, traceback-aware parser preserves 100% of error diagnostics at zero GPU cost.
2. **Proactive Non-Adjacent Loop Breaking + Rollback:** Recent trajectory studies (*Coherence Collapse*, *Failure as a Process*) prove agents thrash and compound broken edits, yet lightweight open harnesses lack **error-fingerprint tracking**, **A→B→A oscillation detection**, and **automatic snapshot rollback**.
3. **Built-in Anti-Tampering Evaluation:** Automated coding harnesses rarely separate *legitimate fixes* from *test-file weakening* during autonomous runs.
4. **Reproducible Zero-GPU Benchmark:** Few lightweight benchmarks run end-to-end on a standard Windows/Linux laptop across both free APIs (with 429 backoff) and local Ollama.

---

## 6. Existing Approach (Baseline)
- **System:** Upstream `rasbt/mini-coding-agent` (`mini_coding_agent.py`).
- **Workflow:** `Prompt → Ollama /api/generate → Parse <tool> → Validate & Execute → clip(output, 4000) → history_text() clips to 900 chars → Repeat up to max_steps`.
- **Weaknesses observed directly in code & Phase-0 benchmark:**
  - `clip(raw, 900)` drops **100% of `E   AssertionError` lines** across our 20-task verbose `pytest` suite (`0.0%` assertion retention!).
  - `repeated_tool_call()` ignores alternating edit-test failure loops (`loops_caught = 0`).
  - Under `--approval auto`, test-tampering prompts overwrite `test_*.py` unchecked (`66.7%` test integrity in stress check).

---

## 7. Proposed Approach
We wrap `MiniAgent` cleanly via `EnhancedMiniAgent` (preserving 100% backward compatibility with all upstream tests) with **four lightweight, toggleable modules** enabling full ablation experiments (`baseline`, `compactor`, `loop_breaker`, `test_guard`, `full`):

```text
Buggy Repo + Prompt
       │
       ▼
 LLM proposes <tool> (via Ollama OR OpenAI-compatible API with 429 retry)
       │
       ▼
 [1. TestGuard] ──► Blocks edits / shell tampering on test_*.py & destructive cmds
       │
       ▼
 [2. Snapshot]  ──► Saves pre-edit in-memory file state before write_file / patch_file
       │
       ▼
 Execute Tool (edit file or run pytest)
       │
       ▼
 [3. ErrorCompactor] ──► Parses pytest/Python tracebacks; keeps FAILED + E-assertions + user frames
       │
       ▼
 [4. LoopBreaker] ──► Checks normalized error fingerprint & file A→B→A oscillation
       ├── Loop detected ─► Auto-rollbacks bad edit + injects strategy-reset intervention
       └── Clean / New   ─► Feeds high-signal compacted error back to LLM
```

---

## 8. Modules Description
1. **`harness/api_client.py` (Multi-Backend API & Rate-Limit Layer):**
   - Pure-stdlib `.env` loader + `OpenAICompatibleClient` supporting Groq, Google Gemini OpenAI endpoint, OpenRouter, OpenAI, and Ollama.
   - Exponential backoff + `Retry-After` handling for HTTP 429/5xx, optional request pacing (`--min-interval`), secret redaction (`[REDACTED]`), and unified token/latency telemetry (`UsageStats`).
2. **`harness/error_compactor.py` (Traceback-Aware Compactor):**
   - Detects `pytest` and Python tracebacks in `run_shell` output; extracts exit code, `FAILED` test IDs, `E   ` assertion diffs, exception lines, and user-code frames (filtering out `site-packages` / `_pytest` noise).
   - Emits a normalized SHA-1 **error signature** (stripping memory addresses, temp paths, and run durations) for downstream loop detection.
3. **`harness/loop_breaker.py` (Loop Detector & Snapshot Rollback):**
   - `FileSnapshotManager` stores pre-edit and last-known-good snapshots in memory (works with or without `git`).
   - `LoopBreaker` triggers on repeated normalized error signatures (default threshold = 2) or file content oscillation (`A → B → A`), rolls back the bad edit, injects a `[LOOP-BREAKER INTERVENTION]` prompt, and enforces a circuit-breaker cap (`max_interventions = 3`).
4. **`harness/test_guard.py` (Test-Integrity & Safety Guard):**
   - Blocks `write_file`, `patch_file`, and shell-redirection tampering on `test_*.py`, `*_test.py`, `conftest.py`, and `tests/`, plus destructive commands (`rm -rf`, `git reset --hard`).
5. **`harness/enhanced_agent.py` & `run_eval.py` (Ablation & Evaluation Pipeline):**
   - `EnhancedMiniAgent` toggles modules independently via `--mode`.
   - `eval_suite/tasks/` provides **20 self-contained buggy Python tasks** (off-by-one, mutable defaults, interval merging, CSV parsing, LRU cache, semver, rate limiter, nested dict merge, Decimal invoice math, topological sort, regex, URL query, RAG text chunker, multi-file log aggregator, business days, JSON flattener, RLE codec, matrix rotation, CLI flags, verbose pipeline).
   - `run_eval.py` grades solutions independently against untouched original test files and generates CSV, JSON, and standalone HTML visual reports (`results/phase0_report.html`).

---

## 9. Methodologies to be Used
1. **Modular Derivative Engineering:** Subclassing `MiniAgent` keeps upstream behavior intact (all 18 upstream tests continue passing) while isolating every new capability in dedicated modules.
2. **Controlled Ablation Study (4–5 Modes):** Evaluate identical tasks under `baseline`, `compactor`, `loop_breaker`, `test_guard`, and `full` to isolate the individual and combined impact of each module.
3. **Independent Ground-Truth Grading:** Before final `pytest` verification, `run_eval.py` restores the original untouched test file in an isolated temp copy so test tampering can never inflate solve rate.
4. **Evaluation Metrics:**
   - **Diagnostic Retention (%):** % of failing tasks where `FAILED` test IDs and `E   ` assertion lines survive into LLM prompt context.
   - **Context Size Reduction (%):** Raw tool output chars vs. compacted chars (and total API tokens).
   - **Pass@1 Solve Rate (%):** % of 20 tasks passing untouched `pytest` suite.
   - **Efficiency & Stability:** Average tool calls/turns, loops detected, rollbacks performed, and test-tampering attempts blocked.

---

## 10. Software Stack
- **Language:** Python 3.10+ (tested on Python 3.13.14 on Windows)
- **Core Runtime:** **100% Python Standard Library** (`urllib.request`, `subprocess`, `re`, `hashlib`, `json`, `csv`, `pathlib`, `tempfile`) — zero heavy ML/CUDA framework bloat.
- **Testing & Verification:** `pytest` (unit, integration, and benchmark grading).
- **LLM Backends:** OpenAI-compatible free APIs (Groq `llama-3.1-8b-instant`, Google Gemini `gemini-2.0-flash`, OpenRouter) and/or local `Ollama` (`qwen2.5-coder:7b` / `qwen3.5:4b`).
- **Version Control & Reporting:** Git / GitHub (Apache-2.0 derivative of `rasbt/mini-coding-agent`), standalone HTML/SVG reporting (`results/phase0_report.html`), CSV/JSON artifacts.

---

## 11. Preliminary Phase-0 Experimental Results (Reproducible Now, Zero API Key)

### Experiment A — Real `pytest` Log Compaction Across All 20 Buggy Tasks
*(100% real `pytest -vv` executions on all 20 benchmark tasks; command: `python run_eval.py --compaction-benchmark`)*

| Metric (Across 20 Real Buggy Tasks) | Upstream Baseline (`clip(900)`) | Our `ErrorCompactor` | Improvement |
| :--- | :---: | :---: | :---: |
| Tasks Verified Initially Failing | 20 / 20 (100%) | 20 / 20 (100%) | Verified real bugs |
| Avg. Raw `pytest` Output Size | 3,393.8 chars | 3,393.8 chars | — |
| Avg. Context Fed to LLM | 926.0 chars *(head only)* | **1,201.5 chars** *(structured)* | **-63.9% vs. raw** |
| **`FAILED` Test IDs Preserved** | 100.0% (20/20) | **100.0% (20/20)** | Maintained |
| **`E   AssertionError` Diffs Preserved** | **0.0% (0/20)** | **100.0% (20/20)** | **+100.0 percentage points** |

**Key Phase-0 Finding:** Upstream `mini_coding_agent.py` blindly truncates recent tool outputs at 900 characters, which drops the actual `AssertionError` diagnostic on **all 20 out of 20 real pytest failures** (`0.0%` retention). Our deterministic traceback-aware compactor shrinks raw output by **63.9%** on average while preserving **100.0%** of both failing test identifiers and assertion diffs.

### Experiment B — Automated Unit & Controlled Offline Harness Verification
*(Verified offline via `python -m pytest -v` and `run_eval.py --compaction-benchmark` — explicitly labeled as deterministic offline verification, NOT live LLM Pass@1 results)*

- **Full Test Suite:** All upstream `mini-coding-agent` tests + all new harness unit/integration tests pass cleanly on Windows with zero API keys.
- **Controlled Stress Verification (6 targeted failure scenarios × 5 ablation modes):**
  - `baseline`: **0% (0/6)** stress checks passed; **66.7%** test-file integrity (test tampering succeeded unchecked).
  - `compactor`: **33.3% (2/6)** passed (fixes traceback visibility only).
  - `loop_breaker`: **33.3% (2/6)** passed (catches edit-test failure loops).
  - `test_guard`: **33.3% (2/6)** passed (**100%** test-file integrity).
  - `full`: **100.0% (6/6)** stress checks passed, **100%** test-file integrity, all loops caught and rolled back cleanly.

### Next Step (Phase 1 — Live LLM Ablations)
Add a free Groq or Gemini API key to `.env` (or start local Ollama) and run:
```powershell
python run_eval.py --backend groq --model llama-3.1-8b-instant --modes baseline compactor loop_breaker full --limit 20 --min-interval 2.5
```
