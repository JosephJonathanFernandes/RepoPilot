# Held-Out Benchmark Results (`v0.2.0` vs `v0.3.0-rc1`)

- **Run Date:** 2026-12-29
- **Code SHAs:** `v0.2.0` (`151b216`) vs `v0.3.0-rc1` (`d7e920d`)
- **Grader / Harness SHA:** `cd80852`
- **Dataset:** 23 held-out repositories (`research/heldout/corpus.json`, `research/heldout/ground_truth.json`)
- **Mode:** Deterministic only (`--no-llm`; optional LLM explanation not evaluated)

## 1. Orientation & Reliability (Grader Output, `research/scripts/analyze_results.py`)

Note: `analyze_results.py` excludes `"unknown"` ground-truth fields from denominators (`Entry`: 19 known, `Run`: 19 known, `Architecture`: 23 known, `Framework`: 22 known) and counts `cmd_corr` / `ep_corr` / `framework_corr` only on known non-null targets; `None == None` agreements are reflected in the `All known (incl. null == null)` table below.

| Version | Completed | Entry (non-null / known) | Run (non-null / known) | Architecture | Framework (non-null / known) | Avg Latency |
| --- | --- | --- | --- | --- | --- | --- |
| `v0.2.0` (`151b216`) | 23/23 | 8/19 | 0/19 | 13/23 | 5/22 | 2.53s |
| `v0.3.0-rc1` (`d7e920d`) | 23/23 | 8/19 | 0/19 | 14/23 | 5/22 | 2.09s |

### Claim-Level Reliability & Evidence Attribution (EAA)

| Version | Supported | Unsupported | Contradicted | Abstained | Unverifiable | EAA |
| --- | --- | --- | --- | --- | --- | --- |
| `v0.2.0` (`151b216`) | 20 | 1 | 17 | 7 | 16 | 8/13 (61.5%) |
| `v0.3.0-rc1` (`d7e920d`) | 21 | 1 | 16 | 7 | 16 | 8/13 (61.5%) |

## 2. Accuracy with Wilson 95% Confidence Intervals & McNemar Exact Paired Test

| Field | Subset | `v0.2.0` (`[95% Wilson CI]`) | `v0.3.0-rc1` (`[95% Wilson CI]`) | Discordant `(b, c)` | McNemar Exact `p` |
| --- | --- | --- | --- | --- | --- |
| **Entry point** | All known (`null == null` incl.) | 12/19 = 63.2% `[41.0%, 80.9%]` | 12/19 = 63.2% `[41.0%, 80.9%]` | `(0, 0)` | 1.0000 |
| **Entry point** | Known non-null only | 8/10 = 80.0% `[49.0%, 94.3%]` | 8/10 = 80.0% `[49.0%, 94.3%]` | `(0, 0)` | 1.0000 |
| **Run command** | All known (`null == null` incl.) | 3/19 = 15.8% `[5.5%, 37.6%]` | 3/19 = 15.8% `[5.5%, 37.6%]` | `(0, 0)` | 1.0000 |
| **Run command** | Known non-null only | 0/5 = 0.0% `[0.0%, 43.4%]` | 0/5 = 0.0% `[0.0%, 43.4%]` | `(0, 0)` | 1.0000 |
| **Architecture** | All known | 13/23 = 56.5% `[36.8%, 74.4%]` | 14/23 = 60.9% `[40.8%, 77.8%]` | `(0, 1)` | 1.0000 |
| **Framework** | All known (`null == null` incl.) | 10/22 = 45.5% `[26.9%, 65.3%]` | 21/22 = 95.5% `[78.2%, 99.2%]` | `(0, 11)` | **0.0010** |
| **Framework** | Known non-null only | 5/6 = 83.3% `[43.6%, 97.0%]` | 5/6 = 83.3% `[43.6%, 97.0%]` | `(0, 0)` | 1.0000 |

`b` = `v0.2.0` correct and `v0.3.0-rc1` wrong; `c` = `v0.2.0` wrong and `v0.3.0-rc1` correct.
