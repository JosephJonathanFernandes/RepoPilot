---
trigger: glob
globs: "tests/**/*.py, validation/**/*.py"
description: "Pytest and synthetic-validation conventions for RepoPilot tests and fixtures."
---

# Test and validation rules

Apply when editing files under `tests/` or `validation/`. Shared invariants are in `AGENTS.md`.

- Mirror the module under test: `repopilot/facts.py` maps to `tests/test_facts.py`; larger cases go in `tests/test_<module>_advanced.py` or `tests/test_<module>_edges.py`.
- Build fixtures under pytest's `tmp_path`; never read `validation/repositories/`, `validation/real_repos/`, or `research/benchmark_corpus/` from a unit test.
- No network access and no `GEMINI_API_KEY` requirement; stub or monkeypatch providers in `repopilot.llm` tests (`GeminiProvider(api_key="test", rate_limit_sleep=0.0)` is the existing pattern).
- One behavior per test; assert on returned values and structures, not on log text or formatting noise. Do not delete, skip, or loosen existing assertions to make a change pass.
- `validation/scenarios.py` is the source of truth for synthetic repos and expectations (`Scenario(name, files, expected)`). `validation/setup_repos.py` deletes and regenerates `validation/repositories/`, `validation/expected/`, and `validation/results/` — always run `validation.runner` afterward; never hand-edit generated JSON.
- Graded `expected` keys: `languages`, `frameworks`, `manifests`, `package_managers`, `important_files`, `entry_points`, `workspaces`, `run_instructions`, `architecture_patterns`. Keep each to the minimal `{"required": [...]}` list.
- Synthetic validation must pass with zero false positives, zero false negatives, and `Overall Findings: None.` in `validation/results/latest.md`. `runner.py` already double-runs each scenario for determinism, and its exit code only checks false positives/negatives.
