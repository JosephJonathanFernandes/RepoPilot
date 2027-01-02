# RepoPilot

[![CI](https://github.com/JosephJonathanFernandes/RepoPilot/actions/workflows/ci.yml/badge.svg)](https://github.com/JosephJonathanFernandes/RepoPilot/actions/workflows/ci.yml)
[![PyPI version](https://img.shields.io/pypi/v/repopilot-engine.svg)](https://pypi.org/project/repopilot-engine/)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Code style: ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff/tree/main/crates/ruff)
[![Type checked: mypy](https://img.shields.io/badge/type%20checked-mypy-blue.svg)](https://mypy-lang.org/)

**A deterministic repository intelligence engine with evidence-backed LLM explanations.**

RepoPilot analyzes unfamiliar codebases and tells you what the project is, how it is structured, where it starts, and how to run it. It builds a factual, inspectable chain of evidence directly from the repository's structure before ever consulting an optional LLM.

> [!NOTE]
> **Honest status (v0.3.0, deterministic mode):** On unseen repositories, entry-point and framework false-positive filtering work reliably, while run-command inference remains weak (`0/5` on non-null apps in held-out v1; `3/5` in held-out v2) and contradicted claims remain non-zero (`16` on held-out v1; `12` on held-out v2).

## Demo

30-second terminal recording running `repopilot` on `spring-projects/spring-petclinic` (`88e37c15`), showing detected run instructions, entry points, runtime vs dev dependencies, and evidence lines ([MP4 version](assets/demo.mp4)):

![RepoPilot Terminal Demo](assets/demo.gif)

## Benchmark Snapshot (Before / After)

![RepoPilot Benchmark Comparison](assets/benchmark_chart.png)

| Dataset | Version (SHA) | Entry (non-null / known) | Run (all known / non-null) | Architecture | Framework (all known) | Contradicted |
| --- | --- | --- | --- | --- | --- | --- |
| Dev (`N=22`) | `v0.2.0` (`151b216`) | 12/22 | 2/22 | 17/22 | 4/22 | 16 |
| Dev (`N=22`) | `v0.3.0-rc1` (`d7e920d`) | 11/22 | 2/22 | 17/22 | 5/22 | 17 |
| Held-out v1 (`N=23`) | `v0.2.0` (`151b216`) | 10/19 (10/12) | 3/19 (0/5) | 13/23 | 10/22 | 17 |
| Held-out v1 (`N=23`) | `v0.3.0-rc1` (`d7e920d`) | 10/19 (10/12) | 3/19 (0/5) | 14/23 | 21/22* | 16 |
| Held-out v2 (`N=20`) | `v0.3.0` (`d49a095`, post-hoc) | 10/17 (7/12) | 13/19 (3/5) | 14/20 | 17/20 | 12 |

*\*Framework `10/22 -> 21/22` (`p = 0.0010`, McNemar exact) reflects removing 11 false-positive labels (`Rust/Cargo`, `Go modules`, `pytest`); non-null framework detection was `5/6` on both versions. See [Benchmark](#benchmark) below for full tables, 95% Wilson CIs, and reproduction commands.*

---

## Example Output

Running `repopilot` against [`spring-projects/spring-petclinic`](https://github.com/spring-projects/spring-petclinic) at commit [`88e37c15`](https://github.com/spring-projects/spring-petclinic/tree/88e37c15cf6fc8490b01bc3e8e2c800cec1ac272):

```text
RepoPilot
----------------------------------------

PROJECT
  Java BACKEND_API application
  Name: spring-petclinic
  Version: 4.0.0-SNAPSHOT
  License: Apache License, Version 2.0
  Homepage: https://www.apache.org/licenses/LICENSE-2.0
  Lines by language: Java: 4,137
  Health signals: tests, CI (3 files), Docker

HOW TO RUN
  ./mvnw spring-boot:run
  Confidence: HIGH

BUILD
  ./mvnw compile
  Confidence: MEDIUM

TEST
  ./mvnw test
  Confidence: MEDIUM

ENTRY POINTS

  HIGH   src/main/java/org/springframework/samples/petclinic/PetClinicApplication.java
         Java file containing public static void main()

ARCHITECTURE
  BACKEND_API (HIGH)

KEY COMPONENTS
  src/
  Supporting directories: .github/, src/test/

DEPENDENCIES
  com.github.ben-manes.caffeine:caffeine
  com.h2database:h2
  com.mysql:mysql-connector-j
  com.puppycrawl.tools:checkstyle
  io.spring.nohttp:nohttp-checkstyle
  jakarta.xml.bind:jakarta.xml.bind-api
  javax.cache:cache-api
  org.postgresql:postgresql
  org.springframework.boot:spring-boot-devtools
  org.springframework.boot:spring-boot-starter-actuator
  org.springframework.boot:spring-boot-starter-cache
  org.springframework.boot:spring-boot-starter-data-jpa
  org.springframework.boot:spring-boot-starter-thymeleaf
  org.springframework.boot:spring-boot-starter-validation
  org.springframework.boot:spring-boot-starter-webmvc
  org.webjars.npm:bootstrap
  org.webjars.npm:font-awesome
  org.webjars:webjars-locator-lite
  Dev/optional: org.springframework.boot:spring-boot-docker-compose, ...

EVIDENCE
  README.md
  docker-compose.yml
  pom.xml
  src/
  src/main/java/org/springframework/samples/petclinic/PetClinicApplication.java
```

## Why RepoPilot?

Most AI repository tools feed raw files into an LLM without a structured static inventory, making it hard to inspect where a claim came from.

RepoPilot takes a deterministic-first approach:

1. **Deterministic first**: A static-analysis engine builds an inventory of the repository without executing repository code.
2. **Evidence-backed**: Findings cite observable files, manifests, or code tokens from the scan.
3. **Optional LLM**: An optional `--explain` layer (not evaluated in the deterministic benchmarks above) can summarize the deterministic inventory using Gemini. **The deterministic inventory is the primary output, not LLM commentary.**

```mermaid
flowchart LR
    A[Target Repository] --> B[scanner.py]
    B --> C[facts.py & workspaces.py]
    C --> D[entrypoints.py & run_instructions.py]
    C --> E[architecture.py & metadata.py]
    D --> F[evidence.py]
    E --> F
    F --> G[report.py / JSON / CLI]
    F -. "--explain (optional)" .-> H[llm.py / Gemini]
    H -.-> G
```

## Installation

Requires Python 3.9 or newer.

### From PyPI / `pipx`

The PyPI distribution is `repopilot-engine` (which installs the `repopilot` CLI command):

```bash
pipx install repopilot-engine
# or with pip:
pip install repopilot-engine
```

### From source (development)

```bash
git clone https://github.com/JosephJonathanFernandes/RepoPilot.git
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
repopilot [PATH] [--explain] [--json | --format {human,json,markdown}] [--output FILE] [--quiet] [--verbose] [--version]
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

The JSON payload contains `inventory`, `facts`, `metadata`, `workspaces`, `entrypoints`, `run_instructions`, and `architecture`. With `--explain --json`, an additional `explanation` object is included; if the LLM call fails, it contains an `error` message instead of aborting the analysis.

Generate a shareable Markdown report:

```bash
repopilot /path/to/repository --format markdown
repopilot /path/to/repository --format markdown --output report.md
```

`--format markdown` renders project metadata, health signals, instructions, workspaces, entry points, architecture, key components, dependencies, and evidence as Markdown. Combine it with `--explain` to append the LLM-powered explanation section; explanation failures are reported in the document without aborting the deterministic report. `--json` is an alias for `--format json`.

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

### Docker & GitHub Action

Run via Docker:

```bash
docker build -t repopilot .
docker run --rm -v "$(pwd):/repo" repopilot .
```

Run in GitHub Actions:

```yaml
- uses: JosephJonathanFernandes/RepoPilot@v0.3.0
  with:
    path: "."
    format: markdown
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
- **Project Metadata**: Extracts project name, version, description, license, homepage/repository URLs, license and CI files, test/Docker health signals, and lines of code by language from root manifests (`pyproject.toml`, `setup.cfg`, `package.json`, `Cargo.toml`, `go.mod`, `pom.xml`, `CMakeLists.txt`) with conservative README fallbacks.
- **Workspaces**: Discovers monorepo declarations and their member packages with names, versions, descriptions, and manifests from npm/yarn/bun `package.json` workspaces, `pnpm-workspace.yaml`, `lerna.json`, Cargo workspaces (`[workspace]` members/excludes and inherited `[workspace.package]` fields), `go.work`, Maven `<modules>`, and Python `[tool.uv.workspace]`. Globs and `!` exclusions are resolved against the scanned inventory.
- **Entry Points**: Locates application starting points (for example `main.go`, `src/index.js`, `__main__.py`, `package.json` `main`/`module`/`exports`/`bin`, resolved `pyproject.toml` console scripts, Cargo `[[bin]]` targets, and Dockerfile entrypoints) as well as library/package roots (`__init__.py` packages, Rust `src/lib.rs` and workspace member crates, module-named Go roots, and C/C++ public headers). Native entry detection ignores commented-out or string-literal code, Rust `build.rs` scripts, and auxiliary directories such as examples, benchmarks, fixtures, fuzzers, and CMake helpers; root entry points are ranked ahead of nested helpers.
- **Run Instructions**: Derives likely install, build, run, and test commands from README/Markdown/reStructuredText sections, `package.json` scripts, Python/Node/Go/Rust/Maven/CMake manifests, Makefiles, and Dockerfiles, including ecosystem test commands (`go test ./...`, `cargo test`, `mvn test`). README extraction only trusts shell-like or unlabeled code blocks, so C++, JSON, and other non-shell examples are not mistaken for commands; standalone `export VAR=...` setup lines are skipped.
- **Architecture**: Classifies the repository into broad patterns (`BACKEND_API`, `FRONTEND`, `CLI_SCRIPT`, `LIBRARY`, `MONOREPO`, `AMBIGUOUS`) and identifies recognizable components and import relationships. Multi-package workspace declarations also classify the repository as `MONOREPO`.

### Supported Ecosystems

- **Python**: `requirements.txt`, `pyproject.toml` (PEP 621, optional dependencies, dependency groups, Poetry, `[tool.uv.workspace]`), `setup.py`, `setup.cfg`, `Pipfile`, `poetry.lock`, `uv.lock`
- **JavaScript/TypeScript**: `package.json`, npm/yarn/pnpm/bun lockfiles, `workspaces` declarations, `pnpm-workspace.yaml`, `lerna.json`, `main`/`module`/`exports`/`bin` entries, conventional entries, built-artifact-to-source resolution
- **Go**: `go.mod`, `go.work` workspace modules, root and nested `package main` commands, module-named library roots, `go test ./...`
- **Rust**: `Cargo.toml`, Cargo workspaces (`members`/`exclude`), `src/main.rs`, named binaries in `src/bin/` and `[[bin]]` targets, library crates (`src/lib.rs`, custom `[lib]` paths, workspace members), `cargo test`
- **Java**: Maven `pom.xml` (including multi-module `<modules>`), `mvnw` wrapper detection, Maven test commands, Spring Boot framework/backend classification
- **C/C++**: CMake projects, public headers, CMake build commands
- **Other source languages**: C#, Ruby, PHP, Kotlin, Swift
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

Live evaluations against real GitHub repositories are kept in a separate, manual research workflow to prevent CI brittleness.

## Benchmark

All benchmarks below were run in deterministic mode (`--no-llm`) on pinned repository commits on 2026-12-29. The optional `--explain` LLM layer was not evaluated.

### Development Set (`N = 22`, `research/corpus.json`)

| Version | Entry | Run | Architecture | Framework | Supported | Unsupported | Contradicted | Abstained | Unverifiable | EAA |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `v0.2.0` (`151b216`) | 12/22 | 2/22 | 17/22 | 4/22 | 26 | 5 | 16 | 8 | 11 | 8/17 (47.1%) |
| `v0.3.0-rc1` (`d7e920d`) | 11/22 | 2/22 | 17/22 | 5/22 | 25 | 5 | 17 | 8 | 11 | 7/17 (41.2%) |

### Development Set — Deterministic vs LLM Arms (`N = 22`, `gemini-2.5-flash`, `2026-12-29`)

Note: LLM arms are non-deterministic (`temperature = 0.2` in `repopilot/llm.py`); `repopilot_d_llm` failed on 1/22 repositories (`11/21` denominators).

| System | Completed | Entry | Run | Architecture | Framework | Supported | Contradicted | Abstained | EAA |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `repopilot_d` | 22/22 | 11/22 | 2/22 | 17/22 | 5/22 | 25 | 17 | 14 | 7/17 (41.2%) |
| `repopilot_d_llm` | 21/22 | 11/21 | 3/21 | 14/21 | 4/21 | 23 | 17 | 5 | 8/16 (50.0%) |
| `gemini_direct` | 22/22 | 11/22 | 3/22 | 19/22 | 3/22 | 27 | 13 | 6 | 8/16 (50.0%) |

### Held-Out Set v1 (`N = 23`, `research/heldout/`, frozen before Phase B)

`unknown` ground-truth fields are excluded from denominators; abstentions (`None` on known non-null targets) are scored separately from contradicted claims.

| Field | Subset | `v0.2.0` (`151b216`) | `v0.3.0-rc1` (`d7e920d`) | McNemar Exact `p` |
| --- | --- | --- | --- | --- |
| **Entry point** | All known (`null == null` incl.) | 14/19 = 73.7% `[51.2%, 88.2%]` | 14/19 = 73.7% `[51.2%, 88.2%]` | 1.0000 |
| **Run command** | All known (`null == null` incl.) | 3/19 = 15.8% `[5.5%, 37.6%]` | 3/19 = 15.8% `[5.5%, 37.6%]` | 1.0000 |
| **Run command** | Known non-null only | 0/5 = 0.0% `[0.0%, 43.4%]` | 0/5 = 0.0% `[0.0%, 43.4%]` | 1.0000 |
| **Architecture** | All known | 13/23 = 56.5% `[36.8%, 74.4%]` | 14/23 = 60.9% `[40.8%, 77.8%]` | 1.0000 |
| **Framework** | All known (`null == null` incl.) | 10/22 = 45.5% `[26.9%, 65.3%]` | 21/22 = 95.5% `[78.2%, 99.2%]` | **0.0010** |
| **Framework** | Known non-null only | 5/6 = 83.3% `[43.6%, 97.0%]` | 5/6 = 83.3% `[43.6%, 97.0%]` | 1.0000 |

### Held-Out Set v2 (`N = 20`, `research/heldout_v2/`, frozen before post-hoc fixes)

| Field | Subset | `v0.3.0-rc1` (`d7e920d`) | Post-hoc (`d49a095`) | McNemar Exact `p` |
| --- | --- | --- | --- | --- |
| **Entry point** | All known (`null == null` incl.) | 10/17 = 58.8% `[36.0%, 78.4%]` | 10/17 = 58.8% `[36.0%, 78.4%]` | 1.0000 |
| **Run command** | All known (`null == null` incl.) | 13/19 = 68.4% `[46.0%, 84.6%]` | 13/19 = 68.4% `[46.0%, 84.6%]` | 1.0000 |
| **Run command** | Known non-null only | 3/5 = 60.0% `[23.1%, 88.2%]` | 3/5 = 60.0% `[23.1%, 88.2%]` | 1.0000 |
| **Architecture** | All known | 14/20 = 70.0% `[48.1%, 85.5%]` | 14/20 = 70.0% `[48.1%, 85.5%]` | 1.0000 |
| **Framework** | All known (`null == null` incl.) | 17/20 = 85.0% `[64.0%, 94.8%]` | 17/20 = 85.0% `[64.0%, 94.8%]` | 1.0000 |

### Held-Out Set v2 — Deterministic vs LLM Arms (`N = 20`, `gemini-2.5-flash`, `2026-12-29`)

| System | Completed | Entry (non-null) | Run (non-null) | Architecture | Framework | Supported | Unsupported | Contradicted | Abstained | Unverifiable | EAA |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `repopilot_d` | 20/20 | 7/17 | 3/19 | 14/20 | 0/20 | 22 | 2 | 12 | 14 | 6 | 9/14 (64.3%) |
| `repopilot_d_llm` | 20/20 | 9/17 | 3/19 | 14/20 | 0/20 | 21 | 5 | 10 | 5 | 15 | 8/14 (57.1%) |
| `gemini_direct` | 20/20 | 9/17 | 1/19 | 16/20 | 1/20 | 21 | 5 | 10 | 5 | 15 | 8/14 (57.1%) |

### Reproduce

```bash
# Development set
python -m research.benchmark_runner --no-llm --output research/results/raw/results_v0.3.0.json
python -m research.scripts.analyze_results --input research/results/raw/results_v0.3.0.json

# Held-out sets (requires cloning pinned SHAs from corpus.json)
python -m research.benchmark_runner --no-llm --corpus research/heldout/corpus.json --ground-truth research/heldout/ground_truth.json --output research/heldout/results_v0.3.0.json
python -m research.benchmark_runner --no-llm --corpus research/heldout_v2/corpus.json --ground-truth research/heldout_v2/ground_truth.json --output research/heldout_v2/results_v0.3.0.json
```

## Project Structure

```text
repopilot/              # Core package
  cli.py                # Command-line interface (single entry point)
  scanner.py            # Repository file inventory scanner
  facts.py              # Language/manifest/dependency extraction
  metadata.py           # Project metadata, health signals, and LOC statistics
  workspaces.py         # Monorepo workspace and package discovery
  entrypoints.py        # Application and library entry-point detection
  run_instructions.py   # Install/build/run/test command inference
  architecture.py       # Architecture pattern, component & relation detection
  evidence.py           # Evidence pack assembly and Markdown formatting
  report.py             # Shareable Markdown report rendering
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
