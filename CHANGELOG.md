# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.3.0] - 2026-12-29

### Changed
- Package distribution renamed to `repopilot-engine` on PyPI (`repopilot` CLI command preserved).
- Separated runtime dependencies (`facts.dependencies`) from development/optional dependencies (`facts.dev_dependencies`) and added static AST parsing of `setup.py` `install_requires`.
- Refined framework detection to eliminate false-positive labels (`Rust/Cargo`, `Go modules`, `pytest`, `tokio`) and added config-file rules (`next.config.*`, `nuxt.config.*`, `angular.json`, `svelte.config.*`, `manage.py`).
- Restricted `python_module` HIGH CLI classification to `__main__.py` or top-level scripts; libraries abstain on run instructions unless an app framework or declared CLI script is present.
- Moved supporting directories (`.github/`, `docs/`, `examples/`, `tests/`, `scripts/`, `tools/`, `benchmarks/`) to `architecture.supporting_directories` and included `src/` in `architecture.components`.

### Added
- Multi-OS CI matrix (`ubuntu-latest`, `windows-latest`, `macos-latest`) and OIDC PyPI + GitHub Release workflow (`.github/workflows/release.yml`).
- Non-execution safety test (`tests/test_safety.py`) and Phase B synthetic regression tests (`tests/test_phase_b_accuracy.py`).
- Two held-out benchmark corpora (`research/heldout/` and `research/heldout_v2/`) with frozen ground truth and statistical evaluation.

## [0.2.0] - 2026-03-31

### Added
- Deterministic static-analysis pipeline (`scanner`, `facts`, `metadata`, `workspaces`, `entrypoints`, `run_instructions`, `architecture`, `evidence`).
- Multi-ecosystem support for Python, JavaScript/TypeScript, Go, Rust, Java (Maven), C/C++ (CMake), Docker, and Makefiles.
- Monorepo workspace discovery (`package.json` workspaces, `pnpm-workspace.yaml`, `lerna.json`, Cargo workspaces, `go.work`, Maven `<modules>`, `[tool.uv.workspace]`).
- Human-readable, JSON (`--json`), and Markdown (`--format markdown`) report outputs.
- Optional Gemini explanation layer (`--explain`) with resilience and rate-limit handling.
- Synthetic validation suite (`validation.runner`) and benchmark harness (`research.benchmark_runner`).
