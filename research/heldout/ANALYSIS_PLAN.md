# Held-Out Benchmark Analysis Plan

**Status:** Frozen before running RepoPilot on `research/heldout/`  
**Code under test:** `v0.2.0` vs `v0.3.0-rc1` (`d7e920d`)  
**Dataset:** 23 held-out repositories in `research/heldout/corpus.json` and `research/heldout/ground_truth.json` (pinned commit SHAs; ground truth committed before Phase B).

## 1. Primary Metrics

1. **Run-command accuracy:** Proportion of repositories with known (`!= "unknown"`) `run_command` where RepoPilot's predicted run command matches ground truth (including `None == None` for libraries that should abstain).
2. **Entry-point accuracy:** Proportion of repositories with known (`!= "unknown"`) `entry_point.answer` where RepoPilot's top predicted entry point matches ground truth.
3. **Contradicted-claim count:** Total number of claims across entry point, run command, and architecture where RepoPilot emitted a non-null prediction that disagrees with known ground truth.

**Scoring rules (frozen in `research/grading.py` and `research/scripts/analyze_results.py`):**
- Fields marked `"unknown"` in ground truth are **excluded from denominators** and from claim counts.
- Returning `None` when ground truth is known non-null is scored as `ABSTAINED`, separate from `CONTRADICTED`.

**Secondary metrics:** Architecture accuracy, Framework accuracy, Supported / Unsupported / Abstained / Unverifiable claim counts, and Evidence Attribution Accuracy (EAA).

## 2. Comparison Design

- **Systems compared:** `v0.2.0` (baseline) vs `v0.3.0-rc1` (Phase B) in deterministic mode (`repopilot_d`).
- **LLM arms diagnosis:** In `research/results/raw/results_v0.2.0.json`, both LLM arms (`repopilot_d_llm`, `gemini_direct`) completed `0/22` because the run used `--no-llm`. Testing `repopilot_d_llm` and `gemini_direct` on dev repo `psf/black` with the local `.env` `GEMINI_API_KEY` returned `HTTP 400 API_KEY_INVALID`. Unless a valid `GEMINI_API_KEY` is provided before the held-out run, both versions will be run with `--no-llm` and zeroed-out LLM columns will be omitted from the final report and README.
- **Execution protocol:** Both `v0.2.0` and `v0.3.0-rc1` will be run in a single session on the same 23 held-out repositories (at their pinned SHAs) and scored by the same grader.
- **Separate tables:** Development-set (22 repos) and held-out (23 repos) results will be reported in separate tables.

## 3. Statistical Plan

- **Confidence intervals:** Report **Wilson 95% confidence intervals** on each accuracy proportion.
- **Paired significance test:** Compare `v0.2.0` vs `v0.3.0-rc1` per field using **McNemar's exact test** (two-sided exact binomial test on discordant pairs $(b, c)$).
- **Power / sample-size caveat:** With $N = 23$ repositories (and smaller denominators for fields marked `"unknown"`), a difference of 2–3 repositories is **not** statistically significant at $\alpha = 0.05$. Small differences will be reported honestly as directional rather than overclaimed.

## 4. Post-Hoc Rule

Detection rules and prompts are frozen at `v0.3.0-rc1`. Any code or prompt change made after inspecting held-out failures will be explicitly labeled **post hoc** and will **not** be folded into the `v0.3.0-rc1` held-out results table.
