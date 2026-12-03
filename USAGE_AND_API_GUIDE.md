# Quick Setup, API Keys & Testing Guide

This project is a derivative extension of [`rasbt/mini-coding-agent`](https://github.com/rasbt/mini-coding-agent) (Apache-2.0, Copyright 2026 Sebastian Raschka).

## 1. Zero-API-Key Testing (Always Run This First!)

You do **not** need any API key or GPU to verify the codebase or produce the Phase-0 preliminary results:

```powershell
# Run all upstream + harness unit & integration tests (offline, zero API key)
python -m pytest -v

# Run the Phase-0 real pytest compaction benchmark (20 tasks) + offline stress verification
python run_eval.py --compaction-benchmark
```

Outputs are saved to `results/`:
- `results/compaction_benchmark.csv` and `results/compaction_summary.json` (real `pytest` runs across all 20 tasks)
- `results/offline_stress_verification.csv` and `results/offline_stress_summary.json` (controlled harness verification)
- `results/phase0_report.html` (open in any browser for visual tables/bars)

---

## 2. Live LLM Testing & API Key Nuances

### Safe Key Handling
1. Copy `.env.example` to `.env`:
   ```powershell
   copy .env.example .env
   ```
2. Paste **one** provider key into `.env`.
3. `.env` is already listed in `.gitignore`—**never commit `.env`** and never paste keys into CLI history or screenshots.
4. `harness/api_client.py` automatically loads `.env` using only Python's stdlib and **redacts your key** (`[REDACTED]`) if any HTTP error message echoes it.

### Free-Tier Rate-Limit Nuances (Handled Automatically)
- **HTTP 429 / 5xx retries:** `OpenAICompatibleClient` automatically retries up to 4 times with exponential backoff and respects server `Retry-After` headers.
- **Request pacing:** Pass `--min-interval 2.5` (seconds between calls) during `run_eval.py` when using strict free tiers (e.g., Groq / Gemini free tiers) to avoid bursting per-minute limits.
- **Keep `--limit 5` first:** Always validate on 5 tasks before running all 20 tasks across multiple ablation modes.

### Live Run Commands

**Option A — Groq Free Tier (Fastest on a regular laptop):**
```powershell
# Set GROQ_API_KEY in .env first
python mini_coding_agent.py --backend groq --mode full --approval ask "Inspect README.md"
python run_eval.py --backend groq --model llama-3.1-8b-instant --modes baseline full --limit 5 --min-interval 2.5
```

**Option B — Google Gemini Free Tier (OpenAI-compatible endpoint):**
```powershell
# Set GEMINI_API_KEY in .env first
python run_eval.py --backend gemini --model gemini-2.0-flash --modes baseline full --limit 5 --min-interval 4.0
```

**Option C — Local Ollama (Zero API key, works offline or on free Colab):**
```powershell
ollama serve
ollama pull qwen2.5-coder:7b
python run_eval.py --backend ollama --model qwen2.5-coder:7b --modes baseline full --limit 5
```

---

## 3. Project Layout

- `mini_coding_agent.py` — Upstream base agent (Apache-2.0) with minimal CLI flags added for `--backend` and `--mode`.
- `harness/api_client.py` — Stdlib OpenAI-compatible client, `.env` loader, 429 retry/backoff, and token usage tracking.
- `harness/error_compactor.py` — Pytest & Python traceback-aware error compactor + normalized error fingerprinting.
- `harness/loop_breaker.py` — Repeated-error & A→B→A file oscillation detector with in-memory snapshot rollback.
- `harness/test_guard.py` — Blocks edits/shell tampering on protected test files (`test_*.py`, `*_test.py`, `tests/`).
- `harness/enhanced_agent.py` — `EnhancedMiniAgent` supporting ablation modes (`baseline`, `compactor`, `loop_breaker`, `test_guard`, `full`).
- `eval_suite/tasks/` — 20 self-contained buggy Python tasks with `pytest` suites.
- `run_eval.py` — Reproducible compaction benchmark, offline stress verifier, live ablation runner, and HTML report generator.
- `tests/` — Upstream tests (`test_mini_coding_agent.py`) + harness tests (`test_harness.py`).
- `PHASE0_CONTENT.md` — Ready-to-paste slide/report content for all 10 Phase-0 sections.
