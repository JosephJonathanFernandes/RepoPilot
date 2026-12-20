# RepoPilot

**A deterministic repository intelligence engine with evidence-backed LLM explanations.**

RepoPilot analyzes unfamiliar codebases and tells you what the project is, how it is structured, where it starts, and how to run it. It builds a factual, inspectable chain of evidence directly from the repository's structure before ever consulting an LLM.

---

## Example Output

Running RepoPilot against a FastAPI service produces a concise map of the codebase:

```text
RepoPilot
----------------------------------------

PROJECT
  Python BACKEND_API application

HOW TO RUN
  uvicorn app.main:app --reload
  Confidence: HIGH

INSTALL
  python -m venv venv
  Confidence: HIGH

TEST
  python -m unittest discover
  Confidence: LOW

ENTRY POINTS

  MEDIUM app/main.py
         Conventional Python entry-point filename (main.py)

ARCHITECTURE
  BACKEND_API (HIGH)

KEY COMPONENTS
  app/models/
  app/routes/
  app/services/

DEPENDENCIES
  fastapi
  uvicorn

EVIDENCE
  README.md
  app/main.py
  app/models/
  app/routes/
  app/services/
  requirements.txt
```

## Why RepoPilot?

Most "AI repository tools" simply feed raw files into an LLM and hope for the best. That approach is prone to hallucination, easily confused by boilerplate, and hard to debug.

RepoPilot takes a different approach:

1. **Deterministic first**: A static-analysis engine builds a factual inventory of the repository with no guessing.
2. **Evidence-backed**: Every conclusion (for example, "this is a FastAPI app") is tied to observable evidence (for example, `requirements.txt` lists `fastapi`).
3. **Optional LLM**: Only after the deterministic facts are gathered can an optional LLM explain *why* the repository is structured the way it is. **The LLM is an explanatory layer, not the authority.**

## Installation

Requires Python 3.9 or newer.

### From source (development)

```bash
git clone https://github.com/yourusername/RepoPilot.git
cd RepoPilot
python -m venv .venv
# Linux/macOS:
source .venv/bin/activate
# Windows (PowerShell):
# .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

For a regular non-editable install:

```bash
pip install .
```

### From PyPI (once published)

```bash
pip install repopilot
```

### Environment setup

RepoPilot optionally uses Google's Gemini model for explanations. Set your API key:

```bash
# Option 1: environment variable
export GEMINI_API_KEY="your-key"

# Option 2: .env file (create from .env.example)
cp .env.example .env
# edit .env with your key
```

RepoPilot automatically loads `.env` via `python-dotenv`, so no extra configuration is needed. Deterministic analysis works without any API key.

## Usage

```text
repopilot [PATH] [--explain] [--json] [--output FILE] [--quiet] [--verbose] [--version]
```

Analyze a repository deterministically:

```bash
repopilot /path/to/repository
```

Analyze the current directory:

```bash
repopilot
```

Append an LLM-powered explanation (requires `GEMINI_API_KEY`):

```bash
repopilot /path/to/repository --explain
```

Output as JSON (useful for scripting and integration):

```bash
repopilot /path/to/repository --json
```

The JSON payload contains `inventory`, `facts`, `entrypoints`, `run_instructions`, and `architecture`. With `--explain --json`, an additional `explanation` object is included; if the LLM call fails, it contains an `error` message instead of aborting the analysis.

Write output to a file:

```bash
repopilot /path/to/repository --output report.txt
```

Suppress informational logs:

```bash
repopilot --quiet
```

Enable debug logging:

```bash
repopilot --verbose
```

Print the version:

```bash
repopilot --version
```

## How It Works

RepoPilot operates in a strict, sequential pipeline:

```text
                  +------------------+
                  |    Repository    |
                  +--------+---------+
                           |
                  +--------v---------+
                  |     Scanner      |
                  +--------+---------+
                           |
         +-----------------+-----------------+
         |                 |                 |
       Facts          Entry Points     Run Instructions
         +-----------------+-----------------+
                           |
                     Architecture
                           |
                     Evidence Pack
                           |
                 +---------+---------+
                 |                   |
         Deterministic Output    Optional LLM
                                     |
                               Explanation
```

### Deterministic Analysis Layers

- **Scanner**: Safely traverses the repository, respects `.gitignore`, and ignores common noise (for example `.git`, `node_modules`, `.venv`, build caches) to build a clean file inventory with line counts.
- **Facts**: Extracts ground truth such as primary languages, package managers, manifests, frameworks, and declared dependencies.
- **Entry Points**: Locates application starting points (for example `main.go`, `src/index.js`, `__main__.py`, `package.json` `main`/`bin`, resolved `pyproject.toml` console scripts, and Dockerfile entrypoints).
- **Run Instructions**: Derives likely install, build, run, and test commands from README/Markdown/reStructuredText sections, `package.json` scripts, Python/Node/Go/Rust/Maven manifests, Makefiles, and Dockerfiles.
- **Architecture**: Classifies the repository into broad patterns (`BACKEND_API`, `FRONTEND`, `CLI_SCRIPT`, `LIBRARY`, `MONOREPO`, `AMBIGUOUS`) and identifies recognizable components and import relationships.

### Supported Ecosystems

- **Python**: `requirements.txt`, `pyproject.toml` (PEP 621, optional dependencies, dependency groups, Poetry), `setup.py`, `setup.cfg`, `Pipfile`, `poetry.lock`, `uv.lock`
- **JavaScript/TypeScript**: `package.json`, npm/yarn/pnpm/bun lockfiles, conventional entries, built-artifact-to-source resolution
- **Go**: `go.mod`, root and nested `package main` commands
- **Rust**: `Cargo.toml`, `src/main.rs`, and named binaries in `src/bin/`
- **Java**: Maven `pom.xml`, `mvnw` wrapper detection, Spring Boot framework/backend classification
- **Other source languages**: C/C++, C#, Ruby, PHP, Kotlin, Swift
- **Build/runtime tooling**: Dockerfiles, docker-compose, Makefiles

### Confidence & Evidence

RepoPilot assigns a confidence level (`HIGH`, `MEDIUM`, `LOW`) to findings. It also distinguishes between observed and referenced files:

- **OBSERVED**: The file physically exists in the repository.
- **REFERENCED**: The file is explicitly declared in configuration (such as a build target in `package.json`) even if the build artifact is not committed to source control.

This prevents RepoPilot from silently ignoring valid entry points simply because a project has not been built yet.

## What RepoPilot does NOT do (Limitations)

To maintain safety and rigor, RepoPilot operates with strict boundaries:

- **It does not execute arbitrary repository code.**
- **It does not install repository dependencies.**
- **It does not guarantee inferred commands will run flawlessly** (it infers the *intended* commands).
- **It does not claim architecture with absolute certainty** (classifications are heuristic).
- **It does not treat LLM output as ground truth** (LLMs only provide commentary on deterministic facts).

## Development & Testing

RepoPilot features a multi-tiered validation suite.

```bash
# Install development dependencies
pip install -e ".[dev]"

# 1. Run unit tests
python -m pytest tests/

# 2. Run synthetic validation against known-good mock repositories
python -m validation.runner

# 3. Build distributions
python -m build
```

### Linting & Type Checking

```bash
# Lint and formatting
ruff check repopilot tests validation research
ruff format --check repopilot tests validation research

# Type check
mypy repopilot
```

Synthetic validation writes reports to `validation/results/latest.json` and `validation/results/latest.md`.

Live evaluations against real GitHub repositories are kept in a separate, manual research workflow to prevent CI brittleness:

```bash
# Run the deterministic benchmark without LLM calls (e.g. first two corpus entries)
python -m research.benchmark_runner --no-llm --limit 2 --output research/results/raw/results.json

# Summarize benchmark results
python -m research.scripts.analyze_results --input research/results/raw/results.json
```

## Project Structure

```text
repopilot/              # Core package
  cli.py                # Command-line interface (single entry point)
  scanner.py            # Repository file inventory scanner
  facts.py              # Language/manifest/dependency extraction
  entrypoints.py        # Application entry-point detection
  run_instructions.py   # Install/build/run/test command inference
  architecture.py       # Architecture pattern, component & relation detection
  evidence.py           # Evidence pack assembly and Markdown formatting
  llm.py                # Optional Gemini-based explanations
  models.py             # Shared data models
  utils.py              # Shared utilities (logging, confidence sorting, TOML loading)
  __main__.py           # `python -m repopilot` support
  scan.py               # Backwards-compatible CLI entry point
tests/                  # Unit tests (unittest/pytest compatible)
validation/             # Synthetic + real-repo validation scenarios
research/               # Benchmarking against ground-truth corpus
```

## License

MIT License. See `LICENSE` for details.
