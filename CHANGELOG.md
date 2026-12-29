# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.2.0] - 2026-03-31

### Added
- Deterministic static-analysis pipeline (`scanner`, `facts`, `metadata`, `workspaces`, `entrypoints`, `run_instructions`, `architecture`, `evidence`).
- Multi-ecosystem support for Python, JavaScript/TypeScript, Go, Rust, Java (Maven), C/C++ (CMake), Docker, and Makefiles.
- Monorepo workspace discovery (`package.json` workspaces, `pnpm-workspace.yaml`, `lerna.json`, Cargo workspaces, `go.work`, Maven `<modules>`, `[tool.uv.workspace]`).
- Human-readable, JSON (`--json`), and Markdown (`--format markdown`) report outputs.
- Optional Gemini explanation layer (`--explain`) with resilience and rate-limit handling.
- Synthetic validation suite (`validation.runner`) and benchmark harness (`research.benchmark_runner`).
