# Held-Out v2 Benchmark Results (`v0.3.0-rc1` vs Post-Hoc `d49a095`)

- **Run Date:** 2026-12-29
- **Code SHAs:** `v0.3.0-rc1` (`d7e920d`) vs post-hoc (`d49a095`)
- **Dataset:** 20 held-out repositories (`research/heldout_v2/corpus.json`, `research/heldout_v2/ground_truth.json`)
- **Mode:** Deterministic only (`--no-llm`; optional LLM explanation not evaluated)

## 1. Orientation & Claim-Level Reliability (`research/scripts/analyze_results.py`)

| Version | Completed | Entry (non-null / known) | Run (non-null / known) | Architecture | Framework (non-null / known) | Supported | Unsupported | Contradicted | Abstained | Unverifiable | EAA |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `v0.3.0-rc1` (`d7e920d`) | 20/20 | 7/17 | 3/19 | 14/20 | 0/20 | 22 | 2 | 12 | 14 | 6 | 9/14 (64.3%) |
| `post-hoc` (`d49a095`) | 20/20 | 7/17 | 3/19 | 14/20 | 0/20 | 22 | 2 | 12 | 14 | 6 | 9/14 (64.3%) |

## 2. Wilson 95% Confidence Intervals & McNemar Exact Paired Test

| Field | Subset | `v0.3.0-rc1` (`[95% Wilson CI]`) | `post-hoc` (`[95% Wilson CI]`) | Discordant `(b, c)` | McNemar Exact `p` |
| --- | --- | --- | --- | --- | --- |
| **Entry point** | All known (`null == null` incl.) | 10/17 = 58.8% `[36.0%, 78.4%]` | 10/17 = 58.8% `[36.0%, 78.4%]` | `(0, 0)` | 1.0000 |
| **Entry point** | Known non-null only | 7/12 = 58.3% `[32.0%, 80.7%]` | 7/12 = 58.3% `[32.0%, 80.7%]` | `(0, 0)` | 1.0000 |
| **Run command** | All known (`null == null` incl.) | 13/19 = 68.4% `[46.0%, 84.6%]` | 13/19 = 68.4% `[46.0%, 84.6%]` | `(0, 0)` | 1.0000 |
| **Run command** | Known non-null only | 3/5 = 60.0% `[23.1%, 88.2%]` | 3/5 = 60.0% `[23.1%, 88.2%]` | `(0, 0)` | 1.0000 |
| **Architecture** | All known | 14/20 = 70.0% `[48.1%, 85.5%]` | 14/20 = 70.0% `[48.1%, 85.5%]` | `(0, 0)` | 1.0000 |
| **Framework** | All known (`null == null` incl.) | 17/20 = 85.0% `[64.0%, 94.8%]` | 17/20 = 85.0% `[64.0%, 94.8%]` | `(0, 0)` | 1.0000 |
| **Framework** | Known non-null only | 0/1 = 0.0% `[0.0%, 79.3%]` | 0/1 = 0.0% `[0.0%, 79.3%]` | `(0, 0)` | 1.0000 |
