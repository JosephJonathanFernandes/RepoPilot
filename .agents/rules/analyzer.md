---
trigger: glob
globs: "repopilot/**/*.py"
description: "Determinism, evidence, and Python 3.9 constraints for RepoPilot analysis modules."
---

# Analyzer module rules

Apply when editing files under `repopilot/`. Shared invariants are in `AGENTS.md`; these are the module-level details.

- Scope: analysis modules (`scanner`, `facts`, `workspaces`, `entrypoints`, `run_instructions`, `architecture`, `evidence`, `metadata`, `report`, `models`, `utils`) must be local and deterministic — no network, subprocess, randomness, wall-clock values, or order-dependent `set`/`dict` iteration. Only `llm.py` may use `urllib.request` and `time` for Gemini calls, and only `cli.py` may import `repopilot.llm`.
- Emit collected items through `utils.sort_by_confidence` or an explicit sort key; two runs on the same repository must produce identical output.
- Evidence support must be grounded in the scanned repository: paths present in the inventory, manifest/dependency names, or observed code tokens. `ArchitecturePattern.evidence` may use short descriptive prose when no path applies (for example `"Contains frontend structure and/or framework"`), but never claims absent from the scan.
- Confidence tiers: `HIGH` only for explicit manifest, config, or source signals; `MEDIUM` for conventional but unconfirmed signals; `LOW` for fallbacks. Do not upgrade confidence without new evidence.
- Put thresholds, keyword sets, and ignore lists at module top as named constants rather than inline literals.
- Keep signatures typed and return concrete types; `mypy repopilot` runs with `disallow_untyped_defs = true`.
- Use Python 3.9-compatible syntax and stdlib (`utils.load_toml` already falls back from `tomllib` to `tomli` on <3.11); `from __future__ import annotations` is the norm.
- Preserve `repopilot/models.py` dataclass fields consumed by `cli.py`, `report.py`, and `validation/runner.py`; adding a field needs a default.
- Do not add `print()` calls or timestamps to analysis or report output. Logging uses the `logging.getLogger("repopilot")` logger configured by `utils.setup_logging()`; CLI errors go to stderr in `cli.py`.
