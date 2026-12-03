# Breaking Failure Loops in Lightweight AI Coding Agents

**Error-Aware Context Compaction, Automatic Rollback, and Test-Integrity Guardrails**

Final-Year B.Tech CSE (AI & ML) Project — **Ananiah Biju Jacob (2362031)**  
*CHRIST (Deemed to be University), Bangalore*

> Built as a modular Apache-2.0 derivative of [`rasbt/mini-coding-agent`](https://github.com/rasbt/mini-coding-agent) (license and upstream compatibility fully preserved).

---

## Why This Project?
Small open-source and free-tier LLMs (4B–8B models) often fail at automated bug fixing—not because they lack Python syntax knowledge, but because the **agent harness** around them:
1. **Cuts off real `pytest` error messages** (upstream blindly clips recent tool output to the first 900 characters, dropping **100%** of `AssertionError` diffs across our 20-task benchmark).
2. **Spins in edit-test failure loops & `A → B → A` file oscillations** without undoing broken edits.
3. **Allows test-file tampering (reward hacking)** under `--approval auto`.
4. **Only supports local Ollama** with no `.env` API configuration, rate-limit backoff, or token tracking.

Instead of GPU-heavy model fine-tuning, this project fixes all four problems deterministically at the **software harness layer** using **100% Python standard library** (zero GPU required).

---

## Architecture & Modules

| Module | File | What It Does |
| :--- | :--- | :--- |
| **Multi-Backend API Client** | `harness/api_client.py` | Pure-stdlib `.env` loader; supports Groq, Gemini, OpenRouter, OpenAI, and Ollama; HTTP 429 exponential backoff + `Retry-After`; secret redaction (`[REDACTED]`); token/latency tracking. |
| **Error Compactor** | `harness/error_compactor.py` | Parses `pytest` and Python tracebacks; preserves exit code, `FAILED` IDs, `E   AssertionError` diffs, and user-code frames; emits normalized SHA-1 error signatures. |
| **Loop Breaker & Rollback** | `harness/loop_breaker.py` | Stores in-memory pre-edit file snapshots; catches repeated error signatures and `A → B → A` file oscillations; auto-rolls back bad edits and injects a strategy-reset intervention. |
| **Test-Integrity Guard** | `harness/test_guard.py` | Blocks file edits and shell tampering on `test_*.py`, `*_test.py`, `conftest.py`, and `tests/`, plus destructive commands (`rm -rf`, `git reset --hard`). |
| **Ablation Agent & Benchmark** | `harness/enhanced_agent.py`, `run_eval.py`, `eval_suite/` | Toggleable modes (`baseline`, `compactor`, `loop_breaker`, `test_guard`, `full`) evaluated on **20 buggy Python tasks** with untouched-test grading and HTML/CSV/JSON reports. |

---

## Phase-0 Preliminary Results (Reproducible Offline, Zero API Key)

### Experiment A — Real `pytest` Compaction Across 20 Buggy Python Tasks
| Metric | Upstream Baseline (`clip(900)`) | Our `ErrorCompactor` | Improvement |
| :--- | :---: | :---: | :---: |
| Tasks Verified Initially Failing | 20 / 20 (100%) | 20 / 20 (100%) | Verified real bugs |
| Avg. Raw `pytest` Output | 3,393.8 chars | 3,393.8 chars | — |
| Avg. Context Sent to LLM | 926.0 chars *(head only)* | **1,201.5 chars** *(structured)* | **-63.9% vs. raw** |
| `FAILED` Test IDs Preserved | 100.0% (20/20) | **100.0% (20/20)** | Maintained |
| **`E   AssertionError` Diffs Kept** | **0.0% (0/20)** | **100.0% (20/20)** | **+100.0 pp** |

### Experiment B — Controlled Offline Failure-Mode Stress Verification (6 Scenarios × 5 Modes)
- `baseline`: **0/6 (0%)** passed, **66.7%** test integrity
- `compactor`: **2/6 (33.3%)** passed
- `loop_breaker`: **2/6 (33.3%)** passed (2 loops caught & rolled back)
- `test_guard`: **2/6 (33.3%)** passed (**100%** test integrity)
- `full`: **6/6 (100%)** passed, **100%** test integrity

---

## Quick Start (No API Key Needed)

```powershell
# 1. Run all automated unit & harness tests (27 passed, 1 Windows-symlink skipped)
python -m pytest -v

# 2. Reproduce the 20-task real pytest compaction benchmark & HTML report
python run_eval.py --compaction-benchmark
```

Open `results/phase0_report.html` in any browser to view the visual charts.

### Phase 1 — Live LLM Ablation Runs (Groq / Gemini / OpenRouter / Ollama)
1. Copy `.env.example` to `.env` and add a free Groq or Gemini API key (never commit `.env`).
2. Run a controlled ablation comparison:
```powershell
python run_eval.py --backend groq --model llama-3.1-8b-instant --modes baseline compactor loop_breaker full --limit 20 --min-interval 2.5
```
See `USAGE_AND_API_GUIDE.md` for full backend setup and CLI flags.

---

## Included Project Documents
- `PHASE0_CONTENT.md` — Structured Phase-0 report & slide content (all 10 sections + results).
- `Phase0_Final_Year_Project_Ananiah_2362031.pptx` — 17-slide CHRIST University presentation deck.
- `USAGE_AND_API_GUIDE.md` — Offline testing + free API key setup guide.
- `results/phase0_report.html` — Standalone visual benchmark report.

---

## License & Attribution
Licensed under **Apache-2.0** (see `LICENSE`). Based on Sebastian Raschka's [`rasbt/mini-coding-agent`](https://github.com/rasbt/mini-coding-agent).
