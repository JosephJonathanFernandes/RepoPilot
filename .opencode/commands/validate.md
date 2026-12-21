---
description: Run the RepoPilot verification gate and report pass/fail for each step
---

Use the `release-check` skill (`.agents/skills/release-check/SKILL.md`) and execute its gate from the repository root. Include the build and wheel smoke test when `pyproject.toml`, packaging, `repopilot/cli.py`, or the `repopilot` console entry point changed, or when `$ARGUMENTS` asks for it. Pass through any `$ARGUMENTS` instruction to continue past failures.

Report a table of step, result (`PASS` / `FAIL` / `NOT RUN`), and a one-line note. For validation, include the status, false-positive/false-negative counts, and the `Overall Findings` content from `validation/results/latest.md`. Stop on the first failure unless asked to continue. Do not fix failures unless asked.
