---
name: analyzer-change
description: Guides changes to RepoPilot's deterministic analysis modules, from baseline capture through unit tests, synthetic validation, and benchmark deltas. Use when modifying heuristics in repopilot/, including scanner ignores, fact extraction, workspace discovery, entry-point scoring, run instructions, architecture patterns, metadata, or evidence output. Don't use for docs-only, CI-only, or pure test refactors that do not change analyzer behavior.
---

# Analyzer change workflow

Use this workflow whenever a change can alter what RepoPilot reports for a repository. The deterministic pipeline is covered by both unit tests and a synthetic validation suite; keep both green.

## 1. Capture the baseline

Run from the repository root before editing:

```powershell
.venv\Scripts\python.exe -m pytest tests/ -q
.venv\Scripts\python.exe -m validation.runner
```

Read `validation/results/latest.md` and record false-positive/false-negative counts and **Overall Findings**. On a clean tree the counts are `0` and findings are `None.`. If they are not, stop and report the existing failures before changing behavior.

## 2. Locate the owning signal

- Decide which module owns the signal: `scanner.py`, `facts.py`, `workspaces.py`, `entrypoints.py`, `run_instructions.py`, `architecture.py`, or `metadata.py`.
- Check module-level constants and threshold tables before adding a new magic number; extend the existing table instead.
- Follow `.agents/rules/analyzer.md`: no `repopilot.llm` import, no network, no randomness or wall-clock values in analysis modules, and no writes to the target repository.

## 3. Implement the change

- Keep dataclasses in `repopilot/models.py` compatible with existing callers and JSON serialization; new optional fields need defaults.
- Ground every emitted reason/source/evidence in the scanned repository; `EntryPoint.existence` stays `OBSERVED` or `REFERENCED` as appropriate.
- Choose confidence conservatively: `HIGH` for explicit manifest/config/code signals, `MEDIUM` for conventional but unconfirmed signals, `LOW` for fallbacks.
- Sort any collection built from sets or filesystem traversal before it is emitted (`utils.sort_by_confidence` or explicit keys).

## 4. Add or update unit tests

- Put tests in the matching `tests/test_<module>.py`; use `tests/test_<module>_advanced.py` for larger synthetic repositories.
- Build repositories under pytest's `tmp_path`; never read `validation/repositories/` or `research/benchmark_corpus/`.
- Run the focused file first:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_<module>.py -q
```

## 5. Keep synthetic validation in parity

- If the change affects graded output, add or extend a scenario in `validation/scenarios.py`. Scenarios are `Scenario(name, files, expected)` entries; `expected` holds `required` lists for the keys the runner grades (`languages`, `frameworks`, `manifests`, `package_managers`, `important_files`, `entry_points`, `workspaces`, `run_instructions`, `architecture_patterns`).
- Edit the scenario, then regenerate fixtures and rerun validation. `setup_repos` deletes `validation/results/` along with `validation/repositories/` and `validation/expected/`, so always run `runner` afterward:

```powershell
.venv\Scripts\python.exe -m validation.setup_repos
.venv\Scripts\python.exe -m validation.runner
```

- Confirm `Status: **PASS**`, zero false positives/negatives, and `Overall Findings: None.` in `validation/results/latest.md`. `runner.py` already runs each scenario twice and flags non-deterministic output under Overall Findings; fix ordering issues rather than deleting expectations.
- If a new expectation fails, fix the analyzer or the scenario — do not remove other expectations to force a pass.

## 6. Measure benchmark impact (when relevant)

Entry-point, architecture, run-instruction, or evidence changes should be measured when `research/benchmark_corpus/` is populated:

```powershell
.venv\Scripts\python.exe -m research.benchmark_runner --no-llm --output research/results/raw/after.json
.venv\Scripts\python.exe -m research.scripts.analyze_results --input research/results/raw/after.json
```

Quote the before/after Entry, Run, Architecture, Framework, and EAA figures from the tool output. If the corpus is missing (it is gitignored), say so instead of estimating numbers.

## 7. Finish with the release gate

Run the `release-check` skill (`.agents/skills/release-check/SKILL.md`) or `/validate`, which covers lint, format check, mypy, pytest, and synthetic validation.

Report the changed signal, the new test/scenario, validation counts and findings, and any benchmark delta.

## Stop conditions

- New false positives, false negatives, or `Overall Findings` entries in validation.
- A fix requires loosening an existing test assertion or editing generated JSON by hand.
- Python 3.10+ syntax or stdlib usage is needed.
