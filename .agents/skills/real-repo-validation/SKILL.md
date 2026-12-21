---
name: real-repo-validation
description: Runs and reviews RepoPilot's manual real-repository evaluation against eight pinned GitHub projects, covering deterministic output, optional LLM explanations, and the report audit checklist. Use when asked to validate against real repositories, refresh validation/real_results, or review a real-repo report. Don't use for the synthetic validation suite (validation.runner) or the metric benchmark (research-benchmark skill).
---

# Real-repository validation

`validation/evaluate_real_repos.py` clones eight GitHub repositories (one per language/category), runs the deterministic pipeline, optionally adds a Gemini explanation, and writes a Markdown report per repository. This is a manual, network-dependent workflow and is not part of CI.

## Run

Run from the repository root; the script uses paths relative to the working directory (`validation/real_repos/`, `validation/real_results/`).

```powershell
.venv\Scripts\python.exe -m validation.evaluate_real_repos
```

- Requires `git` and network access on first run to clone missing repos into `validation/real_repos/`; existing clones are reused, and each report records the checked-out commit SHA.
- Add `--llm` to include Gemini explanations. If `GEMINI_API_KEY` is not set (or `.env` lacks it), Part B records the LLM as skipped instead of failing.
- Output: `validation/real_results/<repo>_<sha7>.md`. Both directories are gitignored; do not commit generated reports unless the user asks.
- Repository list from `REPOSITORIES`: black, fastapi-realworld-example-app, node-express-realworld-example-app, react-redux-realworld-example-app, golang-gin-realworld-example-app, json, spring-petclinic, is-thirteen.

## Reviewing a report

Each report has three parts. Inspect them in order:

1. **Part A — deterministic output:** facts (languages, frameworks, manifests), entry points with confidence/reason, install/build/run/test instructions with source, architecture patterns with evidence. Flag missing or contradicted commands, wrong entry points, unsupported confidence, or evidence that does not match the repository.
2. **Part B — LLM explanation:** verify claims stay within the deterministic evidence; failures are reported, not fatal.
3. **Part C — qualitative audit:** fill the component status table and failure notes (severity, description, evidence that should have led to the correct answer) when the user asks for a completed evaluation.

## Interpreting results

- Reports include timestamps (evaluation date, scan/LLM seconds) and the commit SHA; cite the SHA when comparing runs.
- To re-evaluate after analyzer changes, delete or refresh the affected clone under `validation/real_repos/` and rerun; reports are overwritten per `<repo>_<sha7>.md`.
- Use synthetic validation (`validation.runner`) for regression gating and the `research-benchmark` skill for metric comparisons; real-repo reports are qualitative diagnostics.
