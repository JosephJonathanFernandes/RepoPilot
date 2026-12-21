---
name: research-benchmark
description: Explains and runs RepoPilot's research benchmark, including corpus setup, ground-truth schema, deterministic runs, result analysis, and metric reporting. Use when changing benchmark corpus, ground truth, grading, metrics, or when asked for Entry, Run, Architecture, Framework, or EAA benchmark results. Don't use for the synthetic validation suite in validation/ (use the validation runner commands in AGENTS.md).
---

# Research benchmark workflow

The research layer compares RepoPilot (deterministic) against direct LLM output over a pinned repository corpus.

## Inputs

- `research/corpus.json` — list of `{owner_name, local_path, sha}` entries written by `research/scripts/define_corpus.py`.
- `research/benchmark_corpus/<repo-basename>` — cloned repos, gitignored.
- `research/ground_truth.json` — list of per-repo records:
  `repository`, `entry_point: {answer, evidence}`, `run_command`, `framework`, `architecture`.
- `research/grading.py` — match helpers: entry-point path (case-insensitive, `/` stripped), normalized run command (lowercase, `./` normalized), lowercase framework, architecture substring match.
- `research/metrics.py` — strict accuracy, ESCR/UCR, abstention.
- `research/benchmark_runner.py` — executes systems and writes raw JSON.
- `research/scripts/analyze_results.py` — renders tables for Entry, Run, Architecture, Framework, and EAA.

## 1. Ensure the corpus exists

The corpus is not committed. Check that `research/benchmark_corpus/` contains the repos listed in `research/corpus.json`. If it is missing, it can be cloned with:

```powershell
.venv\Scripts\python.exe research\scripts\define_corpus.py
```

This needs network access and `git`, clones 22 pinned repositories, strips `.git`, and rewrites `research/corpus.json`. Do not run it without confirming network access is acceptable; if it cannot run, report that the benchmark could not be executed instead of estimating results.

## 2. Run the deterministic benchmark

```powershell
.venv\Scripts\python.exe -m research.benchmark_runner --no-llm --output research/results/raw/<name>.json
```

- The default `--output` overwrites `research/results/raw/results_v0.2.0.json`, the committed baseline. Pass a new filename unless the user explicitly wants to refresh the baseline.
- `--limit N` runs only the first N corpus entries for a smoke test.
- LLM systems require `GEMINI_API_KEY` and are skipped without it; do not enable them for routine checks. Omit `--no-llm` only when the user asks for an LLM comparison and the key is configured.

## 3. Analyze results

```powershell
.venv\Scripts\python.exe -m research.scripts.analyze_results --input research/results/raw/<name>.json
```

Add `--output research/results/report_<name>.txt` to persist the report. Quote the actual table figures; never infer or round metrics from memory.

## 4. Edit ground truth or corpus safely

- Ground-truth keys must match `owner_name` in `research/corpus.json`; the runner skips repos with no ground-truth entry.
- Change a ground-truth value only when the current expectation is demonstrably wrong, and state the evidence (for example, the manifest or entry file) in the response.
- Helpers: `research/scripts/generate_ground_truth_template.py` and `research/scripts/populate_ground_truth.py`.
- Keep prompts in `research/prompts/` unchanged unless the benchmark is intentionally being redesigned; note the change in the report.

## 5. Report

Summarize per-system Entry, Run, Architecture, Framework, and EAA, and call out which repositories regressed or improved. Mention the corpus pin (SHA in `corpus.json`) and the exact commands used. Do not commit `research/benchmark_corpus/` or new raw LLM result files unless the user asks.
