# RepoPilot — Agent Instructions

Deterministic repository-intelligence engine: a static-analysis pipeline builds an evidence-backed inventory, and an optional Gemini layer only *explains* it. Python >= 3.9, single package `repopilot/`.

## Commands

Run from the repo root. Local env is `.venv` (Windows, Python 3.14); CI uses bare `python`/`ruff`/`mypy`/`pytest` on Ubuntu 3.9, 3.11, 3.13.

| Task | Command |
| --- | --- |
| Install (editable, dev extras) | `.venv\Scripts\python.exe -m pip install -e ".[dev]"` |
| Unit tests | `.venv\Scripts\python.exe -m pytest tests/ -q` |
| Lint | `.venv\Scripts\ruff.exe check repopilot tests validation research` |
| Format check / fix | `.venv\Scripts\ruff.exe format --check repopilot tests validation research` (drop `--check` to fix) |
| Type check | `.venv\Scripts\mypy.exe repopilot` |
| Synthetic validation | `.venv\Scripts\python.exe -m validation.runner` |
| Regenerate synthetic fixtures | `.venv\Scripts\python.exe -m validation.setup_repos` (deletes `validation/results/`, rebuilds `repositories/` + `expected/`) |
| Real-repo validation | `.venv\Scripts\python.exe -m validation.evaluate_real_repos` (`--llm` optional; see `real-repo-validation` skill) |
| Benchmark (deterministic) | `.venv\Scripts\python.exe -m research.benchmark_runner --no-llm` (needs gitignored corpus) |
| Benchmark analysis | `.venv\Scripts\python.exe -m research.scripts.analyze_results` |
| Build distributions | `.venv\Scripts\python.exe -m build` |
| CLI smoke test | `.venv\Scripts\repopilot.exe --version`, `--help`, `--json .` |

CI (`.github/workflows/ci.yml`): lint, format, mypy, pytest, validation on 3.9/3.11/3.13; `python -m build` + wheel-install smoke on 3.11 only. Ruff targets `py39` (excludes `validation/repositories`, `validation/real_repos`, `research/benchmark_corpus`); mypy covers `repopilot` only with `python_version = "3.11"`, so 3.9 compatibility relies on ruff + the CI 3.9 job.

## Layout

- `repopilot/`: analysis `scanner.py`, `facts.py`, `workspaces.py`, `entrypoints.py`, `run_instructions.py`, `architecture.py`, `evidence.py`, `metadata.py`, `models.py`, `utils.py`; output/CLI `report.py`, `cli.py`, `scan.py`, `__main__.py`; `llm.py` is the only network/LLM module.
- `tests/`: `test_<module>.py` plus `_advanced`/`_edges` suites.
- `validation/`: `scenarios.py` (synthetic repos + expectations), `setup_repos.py` (generates `repositories/`, `expected/`), `runner.py` (writes `results/latest.{json,md}`), `evaluate_real_repos.py` (manual real-repo run).
- `research/`: `corpus.json`, `ground_truth.json`, `grading.py`, `metrics.py`, `benchmark_runner.py`, `scripts/`; `results/raw/` holds committed baselines.

## Non-negotiables

1. **Determinism.** Analysis modules: no network, subprocess, randomness, wall-clock time, or order-dependent `set`/`dict` iteration; sort before emitting. Only `llm.py` (Gemini over `urllib`) and `cli.py` (imports `llm`) are exempt. `validation.runner` double-runs each scenario; non-determinism appears under **Overall Findings**, and its exit code only checks false positives/negatives.
2. **Evidence and confidence.** Findings carry `HIGH`/`MEDIUM`/`LOW` confidence plus support: `EntryPoint.reason` + `existence` (`OBSERVED`/`REFERENCED`), `RunInstruction.source`, `Component`/`ArchitecturePattern.evidence`. Ground support in the scanned repo (paths, manifests, dependencies, observed code) or explicit descriptive prose; never invent support. Tier rules: `.agents/rules/analyzer.md`.
3. **Read-only analysis.** Never write into the analyzed repository; only `--output` writes, to the requested path.
4. **Python 3.9 and style.** Ruff line length 100, target `py39`; `from __future__ import annotations`; no `match` or 3.10+ stdlib. Thresholds and keyword tables are module-level constants.
5. **Generated paths.** Never hand-edit `validation/{repositories,expected,results,real_repos,real_results}/`, `research/{benchmark_corpus,results/raw}/`, `dist/`, `build/`, or `*.egg-info/`. Regenerate with the commands above; replace committed baselines only via `research.benchmark_runner`.
6. **Tests and commits.** Pytest only: no network, API keys, or real repos; fixtures in `tmp_path`; never weaken assertions. Test details: `.agents/rules/tests.md`. Commits use `feat:`, `fix:`, `test:`, `docs:`, `chore:`, `refactor:` with an imperative subject under ~72 chars.

## Verification

Use the `release-check` skill (or `/validate` in OpenCode): lint, format check, mypy, pytest, `validation.runner` (Status PASS, 0 false positives/negatives, `Overall Findings: None.`), plus `python -m build` and the wheel smoke test when packaging or CLI entry points change.
