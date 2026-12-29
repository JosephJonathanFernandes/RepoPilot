# Contributing to RepoPilot

Thanks for your interest in contributing to RepoPilot!

## Setup

```bash
git clone https://github.com/JosephJonathanFernandes/RepoPilot.git
cd RepoPilot
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

## Development Checks

Before opening a pull request, run the full check suite from the repository root:

```bash
ruff check repopilot tests validation research
ruff format --check repopilot tests validation research
mypy repopilot
python -m pytest tests/
python -m validation.runner
```

## Guidelines

- **Determinism:** Analysis modules under `repopilot/` (except `llm.py` and `cli.py`) must remain local, deterministic, and read-only.
- **Evidence:** All findings must be backed by observed or referenced files/tokens in the scanned repository.
- **Python 3.9+:** Keep code compatible with Python 3.9 (`from __future__ import annotations`, no 3.10+ syntax or stdlib).
- **Tests:** Add unit tests using `tmp_path` fixtures without network access or real-repo downloads.
- **Commits:** Use conventional prefixes (`feat:`, `fix:`, `test:`, `docs:`, `chore:`, `refactor:`).
