# Held-Out & Development Benchmark Results (`v0.2.0` vs `v0.3.0-rc1`)

- **Run Date:** 2026-12-29
- **Code SHAs:** `v0.2.0` (`151b216`) vs `v0.3.0-rc1` (`d7e920d`)
- **Grader / Harness SHA:** `cd80852` (with GT convention fix `72dcf6d`)
- **Mode:** Deterministic only (`--no-llm`; optional LLM explanation not evaluated)

## 1. Development Set (`N = 22`, Pinned SHAs)

| Version | Entry | Run | Architecture | Framework | Supported | Unsupported | Contradicted | Abstained | Unverifiable | EAA |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `v0.2.0` (`151b216`) | 12/22 | 2/22 | 17/22 | 4/22 | 26 | 5 | 16 | 8 | 11 | 8/17 (47.1%) |
| `v0.3.0-rc1` (`d7e920d`) | 11/22 | 2/22 | 17/22 | 5/22 | 25 | 5 | 17 | 8 | 11 | 7/17 (41.2%) |

## 2. Held-Out Set (`N = 23`) — Before vs After GT Convention Fix (`72dcf6d`)

Commit `72dcf6d` aligned `serde-rs/serde` (`serde/src/lib.rs`) and `actix/actix-web` (`actix-web/src/lib.rs`) with the dev-set Cargo workspace convention (`tokio/src/lib.rs`). Both versions were re-graded identically.

| Version | GT Revision | Entry (non-null / known) | Run (non-null / known) | Architecture | Framework (non-null / known) | Supported | Unsupported | Contradicted | Abstained | Unverifiable | EAA |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `v0.2.0` | Before (`cd80852`) | 8/19 | 0/19 | 13/23 | 5/22 | 20 | 1 | 17 | 7 | 16 | 8/13 (61.5%) |
| `v0.3.0-rc1` | Before (`cd80852`) | 8/19 | 0/19 | 14/23 | 5/22 | 21 | 1 | 16 | 7 | 16 | 8/13 (61.5%) |
| `v0.2.0` | After (`72dcf6d`) | 10/19 | 0/19 | 13/23 | 5/22 | 22 | 1 | 17 | 7 | 14 | 10/15 (66.7%) |
| `v0.3.0-rc1` | After (`72dcf6d`) | 10/19 | 0/19 | 14/23 | 5/22 | 23 | 1 | 16 | 7 | 14 | 10/15 (66.7%) |

## 3. Held-Out Set (`72dcf6d`) — Wilson 95% CIs & McNemar Exact Paired Test

| Field | Subset | `v0.2.0` (`[95% Wilson CI]`) | `v0.3.0-rc1` (`[95% Wilson CI]`) | Discordant `(b, c)` | McNemar Exact `p` |
| --- | --- | --- | --- | --- | --- |
| **Entry point** | All known (`null == null` incl.) | 14/19 = 73.7% `[51.2%, 88.2%]` | 14/19 = 73.7% `[51.2%, 88.2%]` | `(0, 0)` | 1.0000 |
| **Entry point** | Known non-null only | 10/12 = 83.3% `[55.2%, 95.3%]` | 10/12 = 83.3% `[55.2%, 95.3%]` | `(0, 0)` | 1.0000 |
| **Run command** | All known (`null == null` incl.) | 3/19 = 15.8% `[5.5%, 37.6%]` | 3/19 = 15.8% `[5.5%, 37.6%]` | `(0, 0)` | 1.0000 |
| **Run command** | Known non-null only | 0/5 = 0.0% `[0.0%, 43.4%]` | 0/5 = 0.0% `[0.0%, 43.4%]` | `(0, 0)` | 1.0000 |
| **Architecture** | All known | 13/23 = 56.5% `[36.8%, 74.4%]` | 14/23 = 60.9% `[40.8%, 77.8%]` | `(0, 1)` | 1.0000 |
| **Framework** | All known (`null == null` incl.) | 10/22 = 45.5% `[26.9%, 65.3%]` | 21/22 = 95.5% `[78.2%, 99.2%]` | `(0, 11)` | **0.0010** |
| **Framework** | Known non-null only | 5/6 = 83.3% `[43.6%, 97.0%]` | 5/6 = 83.3% `[43.6%, 97.0%]` | `(0, 0)` | 1.0000 |

Note: The framework improvement (`10/22 -> 21/22`, `p = 0.0010`) comes entirely from eliminating 11 false-positive framework labels (`Rust/Cargo`, `Go modules`, `pytest`); detection of actual non-null frameworks remained `5/6` on both versions.
