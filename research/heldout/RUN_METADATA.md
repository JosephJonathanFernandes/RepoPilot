# Held-Out Benchmark Run Metadata

- **Date:** 2026-12-29
- **OS:** Windows (win32)
- **Python:** 3.14.2
- **Harness / Grader SHA:** `cd80852` (`main`)
- **v0.2.0 Code SHA:** `151b216` (`venv_v020`)
- **v0.3.0-rc1 Code SHA:** `d7e920d` (`venv_v030`, tag `v0.3.0-rc1`)
- **LLM mode:** `--no-llm` (deterministic mode only)

## Exact Commands

```powershell
# v0.2.0 (151b216)
venv_v020\Scripts\python.exe research\benchmark_runner.py --no-llm --corpus research/heldout/corpus.json --ground-truth research/heldout/ground_truth.json --output research/heldout/results_v0.2.0.json

# v0.3.0-rc1 (d7e920d)
venv_v030\Scripts\python.exe research\benchmark_runner.py --no-llm --corpus research/heldout/corpus.json --ground-truth research/heldout/ground_truth.json --output research/heldout/results_v0.3.0-rc1.json
```
