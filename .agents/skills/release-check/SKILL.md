---
name: release-check
description: Runs RepoPilot's complete verification gate in order (lint, format check, mypy, pytest, synthetic validation, build, and CLI smoke test) and reports pass or fail per step. Use before committing, pushing, opening a PR, or cutting a release, or whenever asked whether the repository is ready to ship. Don't use as a substitute for the benchmark or real-repository evaluation workflow.
---

# Release check

Run the gate from the repository root. Execute steps in order and stop at the first failure unless the user asks you to continue past it. Never report a step as passing without running it in this session.

## Gate

1. Lint

```powershell
.venv\Scripts\ruff.exe check repopilot tests validation research
```

2. Format check

```powershell
.venv\Scripts\ruff.exe format --check repopilot tests validation research
```

3. Type check (`repopilot` only, matching CI)

```powershell
.venv\Scripts\mypy.exe repopilot
```

4. Unit tests

```powershell
.venv\Scripts\python.exe -m pytest tests/ -q
```

5. Synthetic validation

```powershell
.venv\Scripts\python.exe -m validation.runner
```

Open `validation/results/latest.md` and confirm `Status: **PASS**`, zero false positives, zero false negatives, and `Overall Findings: None.`. Check Overall Findings explicitly: `runner.py`'s exit code only fails on false positives/negatives, so non-deterministic output can appear there while the command still exits 0.

6. Build and wheel smoke test (required when packaging, `pyproject.toml`, or CLI entry points changed; recommended before a release)

```powershell
.venv\Scripts\python.exe -m build
$tmp = Join-Path $env:TEMP "repopilot-wheel-check"
if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp }
.venv\Scripts\python.exe -m venv $tmp
$wheel = (Get-ChildItem dist\repopilot-*.whl | Sort-Object LastWriteTime | Select-Object -Last 1).FullName
& "$tmp\Scripts\python.exe" -m pip install --quiet $wheel
& "$tmp\Scripts\repopilot.exe" --version
& "$tmp\Scripts\repopilot.exe" --help
& "$tmp\Scripts\repopilot.exe" --json . | Out-Null
Remove-Item -Recurse -Force $tmp
```

This mirrors the CI wheel-install job in `.github/workflows/ci.yml`, which runs only on Python 3.11, without replacing the editable dev install in `.venv`.

7. Working tree review

```powershell
git status --short
git diff --stat
```

Confirm no generated or ignored artifacts were added: `validation/repositories/`, `validation/expected/`, `validation/results/`, `validation/real_repos/`, `validation/real_results/`, `research/benchmark_corpus/`, `dist/`, `build/`, `*.egg-info/`, `__pycache__/`.

## Reporting

Return a compact table with step, command, result (`PASS`/`FAIL`/`NOT RUN`), and a one-line note. On failure include the first actionable error lines and the file:line if available. Do not auto-fix unrelated failures, and do not commit or push unless the user asks.

## Notes

- CI also runs the same steps on Python 3.9, 3.11, and 3.13 via `.github/workflows/ci.yml`.
- Benchmark and real-repo evaluation are not part of CI. Run them only when analyzer behavior changed or the user asks.
